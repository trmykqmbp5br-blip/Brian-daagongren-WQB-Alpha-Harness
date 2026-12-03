"""Unit tests (T20) for the payout workflow pipeline refactor.

Covers the four acceptance areas from the handover doc:
  - compile-spec: field-missing / 90d-ban / VECTOR wrap / group_backfill cap /
    Batch packing + MD5 dedup
  - run-wave --dry-run: multi-slot dispatch, RA unpack, margin_bps normalize
  - evolve-payout: strong-negative reverse + high-potential KB matrix
  - rank-payout: daily-incremental SelfCorr matrix + greedy orthogonal selector
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimSettings
from wqb_harness.core.storage import StorageManager, compute_alpha_md5
from wqb_harness.pipelines import auto_evolve_payout as evolve_mod
from wqb_harness.pipelines import hypothesis_compiler as hc
from wqb_harness.pipelines import payout_ranker as pr
from wqb_harness.pipelines import wave_executor as we
from wqb_harness.pipelines.harness_cli import main as harness_main
from wqb_harness.pipelines.payout_common import (
    normalize_margin_bps,
    pack_exact_batches,
    settings_from_dict,
)

CFG = load_settings()


def _mkdb(tmp_path: Path, name: str = "t.db") -> StorageManager:
    return StorageManager(db_path=tmp_path / name, config=CFG)


def _seed_fields(st: StorageManager, fields: list[tuple[str, str, str]]) -> None:
    """fields: list of (field_id, field_type, dataset_id)."""
    with st._connect() as conn:
        for fid, ftype, ds in fields:
            conn.execute(
                "INSERT OR IGNORE INTO datafields_cache "
                "(region,delay,universe,instrument_type,dataset_id,field_id,field_type,description,updated_at) "
                "VALUES('DEU',1,'TOP500','EQUITY',?,?,?,'',datetime('now'))",
                (ds, fid, ftype),
            )


def _seed_alpha(
    st: StorageManager,
    aid: str,
    expr: str,
    *,
    sharpe: float,
    dataset: str = "ds1",
    pnl: dict[str, float] | None = None,
    prod_corr: float | None = None,
    decay: int = 4,
    slot_type: str = "PPA",
) -> None:
    """Persist one PENDING_REVIEW alpha.

    ``slot_type`` defaults to PPA on purpose: these fixtures use tiny expressions
    (e.g. ``rank(f1)``) which the platform force-routes to Power Pool anyway. Leaving
    it at the schema default "RA" would make the submitter reject the fixture for a
    Lesson 61 violation instead of exercising the behaviour under test.
    """
    settings = SimSettings(region="DEU", universe="TOP500", delay=1,
                           neutralization="INDUSTRY", decay=decay, truncation=0.03)
    st.record_sim_result(
        __import__("wqb_harness.core.models", fromlist=["SimResult"]).SimResult(
            alpha_id=aid, expression=expr, settings=settings,
            sharpe=sharpe, fitness=sharpe * 0.9, margin_bps=25.0,
            checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
            pnl_series=pnl,
        ),
        dataset_id=dataset,
        fail_ra_count=0,
        status="PENDING_REVIEW",
        tier=2,
        prod_corr=prod_corr,
        slot_type=slot_type,
    )


# ---------------------------------------------------------------------------
# Common helpers
# ---------------------------------------------------------------------------

def test_normalize_margin_bps_fraction_and_bps() -> None:
    assert normalize_margin_bps(0.0025) == pytest.approx(25.0)
    assert normalize_margin_bps(28.5) == pytest.approx(28.5)
    assert normalize_margin_bps(None) == 0.0


def test_pack_batches_absorbs_sub_minimum_remainder() -> None:
    """Elastic window: 12 expressions -> 10 + 2, never a dropped remainder."""
    st = settings_from_dict({"region": "DEU"})
    batches, rem = pack_exact_batches([f"rank(f{i})" for i in range(12)], st, "ds")
    assert [len(b["expressions"]) for b in batches] == [10, 2]
    assert rem == 0


def test_pack_batches_reports_true_remainder() -> None:
    """A single leftover cannot form a legal batch and is reported for carry-forward."""
    st = settings_from_dict({"region": "DEU"})
    batches, rem = pack_exact_batches([f"rank(f{i})" for i in range(11)], st, "ds")
    assert [len(b["expressions"]) for b in batches] == [9, 2]
    assert rem == 0
    lone, rem1 = pack_exact_batches([f"rank(f{i})" for i in range(1)], st, "ds")
    assert lone == [] and rem1 == 1


def test_wave_loader_rejects_single_sim(tmp_path: Path) -> None:
    p = tmp_path / "bad.json"
    p.write_text(
        json.dumps([{"expressions": ["a"], "settings": {"region": "DEU"}}]), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="2..10"):
        we.load_wave_batches([p])


def test_wave_loader_enforces_glb_cap(tmp_path: Path) -> None:
    """GLB allows 4-5 expressions per task, so 6 must be rejected."""
    p = tmp_path / "glb.json"
    p.write_text(
        json.dumps([{"expressions": [f"e{i}" for i in range(6)], "settings": {"region": "GLB"}}]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="2..5"):
        we.load_wave_batches([p])


# ---------------------------------------------------------------------------
# compile-spec
# ---------------------------------------------------------------------------

def _spec() -> dict:
    return {
        "spec_name": "unit", "region": "DEU", "universe": "TOP500", "delay": 1,
        "dataset_id": "ds1",
        "pillars": {"a": ["f1", "f2"], "b": ["f3", "f4"]},
        "crowding_field": "f5",
        "templates": ["standalone_rank", "pair_sum_gaussian"],
        "grid": {"decay": [3], "neutralization": ["INDUSTRY"], "truncation": [0.03]},
    }


def test_compile_spec_missing_field_rejected(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds1")])
    with pytest.raises(hc.SpecValidationError, match="not found"):
        hc.compile_spec(_spec(), storage=st)


def test_compile_spec_90d_ban_rejected(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [
        ("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"),
        ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1"),
        ("f5", "MATRIX", "ds1"),
    ])
    recent = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    st.record_submitted_field_usage(region="DEU", field_ids=["f2"],
                                   alpha_id="BAN", submitted_at=recent)
    with pytest.raises(hc.SpecValidationError, match="90-day"):
        hc.compile_spec(_spec(), storage=st)


def test_compile_spec_vector_wrap_and_batch_window(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [
        ("f1", "VECTOR", "ds1"), ("f2", "MATRIX", "ds1"),
        ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1"),
        ("f5", "MATRIX", "ds1"),
    ])
    result = hc.compile_spec(_spec(), storage=st)
    dumped = json.dumps(result["batches"], ensure_ascii=False)
    assert "vec_avg(f1)" in dumped
    assert "ts_backfill" in dumped
    assert all(2 <= len(b["expressions"]) <= 10 for b in result["batches"])
    assert result["summary"]["total_sims"] == sum(
        len(b["expressions"]) for b in result["batches"]
    )


def test_compile_spec_md5_dedup_against_db(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [
        ("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"),
        ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1"),
        ("f5", "MATRIX", "ds1"),
    ])
    spec = {**_spec(), "templates": ["standalone_rank"]}
    # pre-record one expression that the compiler will generate
    expr = "rank(ts_backfill(f1, 63))"
    settings = settings_from_dict({"region": "DEU", "universe": "TOP500", "delay": 1,
                                   "neutralization": "INDUSTRY", "decay": 3, "truncation": 0.03})
    st.record_sim_result(
        __import__("wqb_harness.core.models", fromlist=["SimResult"]).SimResult(
            alpha_id="EXIST", expression=expr, settings=settings, checks=[],
        ),
        dataset_id="ds1",
    )
    res = hc.compile_spec(spec, storage=st)
    assert res["summary"]["per_grid"][0]["already_in_db"] >= 1


def test_group_backfill_counter_and_cap() -> None:
    assert hc.count_group_backfill("group_backfill(a,1)+group_backfill(b,2)") == 2
    with pytest.raises(hc.SpecValidationError, match="group_backfill"):
        hc.enforce_group_backfill_limit(
            "group_backfill(a,1)+group_backfill(b,2)+group_backfill(c,3)", 2
        )


# ---------------------------------------------------------------------------
# run-wave --dry-run
# ---------------------------------------------------------------------------

def test_run_wave_dry_run_multislot_and_pending_review(tmp_path: Path) -> None:
    db = tmp_path / "dry.db"
    batches = []
    for i in range(8):
        batches.append({
            "dataset_id": "ds",
            "settings": {"region": "DEU", "universe": "TOP500", "delay": 1,
                         "neutralization": "INDUSTRY", "decay": 3, "truncation": 0.03},
            "expressions": [f"rank(f{i}_{j})" for j in range(4)],
        })
    # expression_gate is now the last line of defense at run_wave entry: every
    # field must exist in datafields_cache. Seed the wave fields accordingly.
    st = StorageManager(db_path=db, config=CFG)
    _seed_fields(st, [(f"f{i}_{j}", "MATRIX", "ds") for i in range(8) for j in range(4)])
    wave = tmp_path / "wave.json"
    wave.write_text(json.dumps(batches), encoding="utf-8")
    summary = we.run_waves_parallel(
        [wave], slots=4, dry_run=True, db_path=db,
    )
    assert summary["slots"] == 4
    assert not summary["errors"]
    assert sum(v["sims"] for v in summary["per_slot"].values()) == 32
    st = StorageManager(db_path=db, config=CFG)
    with st._connect() as conn:
        statuses = [r[0] for r in conn.execute("SELECT status FROM alphas_record")]
    assert statuses and set(statuses) == {"PROMISING"}


# ---------------------------------------------------------------------------
# evolve-payout
# ---------------------------------------------------------------------------

def test_evolve_rule_a_reverse_and_rule_c_matrix(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    # evolve outputs must pass the unified expression_gate: seed all fields,
    # including the crowding field used by the KB weapons.
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds2"), ("global_institutional_preference_rank", "MATRIX", "ds9")])
    # Rule A requires BOTH sharpe <= amplify_neg_max_sharpe AND
    # fitness <= amplify_neg_max_fitness (config-driven, decision-tree rule).
    # _seed_alpha sets fitness = sharpe * 0.9, so -1.30 gives -1.17.
    qcfg = CFG.get("quick_mode") or {}
    neg_sh = float(qcfg.get("amplify_neg_max_sharpe", -0.90))
    neg_fit = float(qcfg.get("amplify_neg_max_fitness", -0.40))
    _seed_alpha(st, "NEG1", "rank(f1)", sharpe=neg_sh - 0.40, dataset="ds1")
    # Too-weak negative: just above the config window so BOTH metrics stay out.
    # _seed_alpha sets fitness = sharpe * 0.9; pick a value where fitness > cap too.
    # Use a distinct expression so MD5 dedup does not overwrite NEG1.
    weak_sh = max(neg_sh, neg_fit / 0.9) + 0.05
    _seed_alpha(st, "WEAKNEG", "zscore(f1)", sharpe=weak_sh, dataset="ds1")
    _seed_alpha(st, "HI1", "rank(f2)", sharpe=1.80, dataset="ds2", prod_corr=0.65)

    rev = evolve_mod.rule_a_reverse(st, region="DEU")
    assert any(c["expressions"][0].startswith("reverse(") for c in rev)
    assert all("WEAKNEG" not in c["parent_alpha_ids"] for c in rev), "weak negative signal must not be flipped"

    kb = evolve_mod.rule_c_kb_matrix(st, region="DEU")
    joined = " ".join(c["expressions"][0] for c in kb)
    # F1: symptom-mapped weapons only, not a blind cross-product; each child
    # passes the gate and carries a real rule label + lineage.
    assert joined, "Rule C must emit candidates for high-Sharpe parents"
    assert any(c["rule"].startswith("C_") for c in kb)
    assert all(c.get("parent_alpha_ids") for c in kb)
    assert any(op in joined for op in ("quantile(", "trade_when(", "hump(", "winsorize("))

    result = evolve_mod.evolve(st, region="DEU", max_batches=10)
    assert result["summary"]["batches"] >= 1
    assert result["summary"]["total_sims"] == result["summary"]["batches"] * 4
    assert all(len(b["expressions"]) == 4 for b in result["batches"])


# ---------------------------------------------------------------------------
# rank-payout
# ---------------------------------------------------------------------------

def _pnl(n: int = 60, drift: float = 0.01, seed: int = 0) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2022-01-03", periods=n)
    cum = np.cumsum(rng.normal(drift, 0.01, size=n))
    return {d.strftime("%Y-%m-%d"): float(v) for d, v in zip(dates, cum)}


def test_pairwise_self_corr_and_greedy_selector(tmp_path: Path) -> None:
    pnl_a = _pnl(seed=1)
    # b identical to a -> corr 1.0 (must be excluded)
    pnl_b = dict(pnl_a)
    # c independent -> low corr
    pnl_c = _pnl(seed=99)
    scored = [
        {"alpha_id": "A", "payout_score": 1.0, "pnl_json": json.dumps(pnl_a)},
        {"alpha_id": "B", "payout_score": 0.9, "pnl_json": json.dumps(pnl_b)},
        {"alpha_id": "C", "payout_score": 0.8, "pnl_json": json.dumps(pnl_c)},
    ]
    corr = pr.pairwise_self_corr(scored, rolling_years=4)
    assert not corr.empty
    assert float(corr.loc["A", "B"]) > 0.95
    selected = pr.greedy_orthogonal_select(scored, corr, top_n=3, max_pair_corr=0.55)
    ids = [r["alpha_id"] for r in selected]
    assert "A" in ids
    # B is a mirror of A and must not coexist with A
    assert not ("A" in ids and "B" in ids)
    # Verify every selected pair <= threshold
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            assert float(corr.loc[ids[i], ids[j]]) <= 0.55


def test_rank_payout_tiers_and_report(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO os_alphas_pnl (alpha_id,region,universe,delay,expression,submitted_at,pnl_json) "
            "VALUES('OS1','USA','TOP3000',1,'rank(x)','2024-01-01',?)",
            (json.dumps(_pnl(seed=7)),),
        )
    _seed_alpha(st, "A1", "rank(f1)", sharpe=2.0, prod_corr=0.50, pnl=_pnl(seed=3))
    _seed_alpha(st, "A2", "rank(f2)", sharpe=1.9, prod_corr=None, pnl=_pnl(seed=5))
    result = pr.rank_payout(st, region="DEU", cfg=CFG, top_n=2, max_pair_corr=0.55)
    assert result["tier_a_count"] == 1
    assert result["tier_b_count"] == 1
    assert len(result["scored"]) == 2
    assert "# DEU Model Payout Ranking" in result["report"]


# ---------------------------------------------------------------------------
# CLI registration smoke
# ---------------------------------------------------------------------------

def test_cli_registers_all_payout_subcommands() -> None:
    from wqb_harness.pipelines.harness_cli import _build_parser
    parser = _build_parser(16)
    help_text = parser.format_help()
    for cmd in ("run-wave", "prodcorr-daemon", "compile-spec",
                "evolve-payout", "rank-payout"):
        assert cmd in help_text
