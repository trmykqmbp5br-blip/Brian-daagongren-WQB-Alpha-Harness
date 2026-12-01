"""Tests for Quick Mode (unlimited screening) + Promote-Quick -> Full verification funnel."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.pipelines import payout_common as pc
from wqb_harness.pipelines import payout_ranker as pr
from wqb_harness.pipelines import prodcorr_daemon as pcd
from wqb_harness.pipelines import quick_promoter as qp
from wqb_harness.pipelines import wave_executor as we
from wqb_harness.pipelines.harness_cli import main as harness_main
from wqb_harness.tests.test_payout_workflow import CFG, _mkdb, _pnl, _seed_fields, _spec


def test_sim_settings_quick_mode_payload_and_validation() -> None:
    s = SimSettings(region="DEU", simulation_mode="quick", visualization=True)
    assert s.simulation_mode == "QUICK"
    payload = s.to_wqb_payload()
    assert payload["simulationMode"] == "QUICK"
    assert payload["visualization"] is False

    s_full = SimSettings(region="DEU", simulation_mode="FULL", visualization=True)
    assert s_full.to_wqb_payload()["simulationMode"] == "FULL"
    assert s_full.to_wqb_payload()["visualization"] is True

    with pytest.raises(ValueError, match="simulation_mode"):
        SimSettings(simulation_mode="INVALID")


def test_record_results_isolates_quick_status_and_excludes_from_pc_and_ranker(tmp_path: Path) -> None:
    db = tmp_path / "q.db"
    st = _mkdb(tmp_path, "q.db")
    q_settings = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=6, truncation=0.03, simulation_mode="QUICK")
    res_cand = SimResult(
        alpha_id="Q_CAND", expression="rank(f1)", settings=q_settings,
        sharpe=1.80, fitness=1.20, margin_bps=25.0, checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
        pnl_series=_pnl(seed=1),
    )
    res_low = SimResult(
        alpha_id="Q_LOW", expression="rank(f2)", settings=q_settings,
        sharpe=0.80, fitness=0.40, margin_bps=15.0, checks=[{"name": "LOW_SHARPE", "result": "FAIL"}],
        pnl_series=_pnl(seed=2),
    )
    counters = pc.record_results(st, [res_cand, res_low], dataset_id="ds1", cfg=CFG)
    assert counters["quick_candidates"] == 1
    assert counters["zero_fail"] == 0

    with st._connect() as conn:
        statuses = dict(conn.execute("SELECT alpha_id, status FROM alphas_record").fetchall())
    assert statuses["Q_CAND"] == "QUICK_CANDIDATE"
    assert statuses["Q_LOW"] == "QUICK_SIMULATED"

    # Excluded from prodcorr_daemon & payout_ranker
    pc_res = pcd.run_daemon(region="DEU", dry_run=True, db_path=db, max_checks=5, once=True)
    assert pc_res["checked"] == 0
    rank_res = pr.rank_payout(st, region="DEU", cfg=CFG, top_n=8)
    assert rank_res["tier_a_count"] == 0
    assert rank_res["tier_b_count"] == 0


def test_wave_executor_quick_unlimited_quota_and_full_in_place_upgrade(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "upgrade.db"
    st = _mkdb(tmp_path, "upgrade.db")
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"), ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1")])

    class _MockAdapter:
        def __init__(self, mode_seen: list[str]) -> None:
            self.mode_seen = mode_seen

        def submit_multi_simulation(self, exprs, settings, **kwargs):
            self.mode_seen.append(settings.simulation_mode)
            return [
                SimResult(
                    alpha_id=f"{settings.simulation_mode}_{i}",
                    expression=e,
                    settings=settings,
                    sharpe=1.9,
                    fitness=1.3,
                    margin_bps=28.0,
                    checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
                    pnl_series=_pnl(seed=10 + i),
                )
                for i, e in enumerate(exprs)
            ]

    seen_modes: list[str] = []
    monkeypatch.setattr(we, "make_storage_and_adapter", lambda cfg, dry_run, db_path=None: (st, _MockAdapter(seen_modes)))

    # 1. QUICK mode runs even with daily_sim_limit=0 (unlimited daily quota)
    zero_quota_cfg = {**CFG, "quota": {**CFG.get("quota", {}), "daily_sim_limit": 0}}
    batch_quick = [{
        "dataset_id": "ds1",
        "settings": {"region": "DEU", "universe": "TOP500", "delay": 1, "neutralization": "INDUSTRY", "decay": 6, "truncation": 0.03, "simulation_mode": "QUICK"},
        "expressions": ["rank(f1)", "rank(f2)", "rank(f3)", "rank(f4)"],
    }]
    res_q = we.run_wave_batches(batch_quick, dry_run=False, db_path=db, config=zero_quota_cfg, global_slots=0)
    assert res_q["sims"] == 4
    assert seen_modes == ["QUICK"]

    with st._connect() as conn:
        st_q = {r[0] for r in conn.execute("SELECT status FROM alphas_record").fetchall()}
    assert st_q == {"QUICK_CANDIDATE"}

    # 2. FULL mode allows re-running the same MD5s and upgrades them in-place to PENDING_REVIEW
    live_quota_cfg = {**CFG, "quota": {**CFG.get("quota", {}), "daily_sim_limit": 100}}
    batch_full = [{
        "dataset_id": "ds1",
        "settings": {"region": "DEU", "universe": "TOP500", "delay": 1, "neutralization": "INDUSTRY", "decay": 6, "truncation": 0.03, "simulation_mode": "FULL"},
        "expressions": ["rank(f1)", "rank(f2)", "rank(f3)", "rank(f4)"],
    }]
    res_f = we.run_wave_batches(batch_full, dry_run=False, db_path=db, config=live_quota_cfg, global_slots=0)
    assert res_f["sims"] == 4
    assert res_f["zero_fail"] == 4
    assert seen_modes == ["QUICK", "FULL"]

    with st._connect() as conn:
        rows = conn.execute("SELECT alpha_id, status FROM alphas_record").fetchall()
    assert len(rows) == 4
    assert all(r[1] == "PENDING_REVIEW" and str(r[0]).startswith("FULL_") for r in rows)


def test_promote_quick_strict_vs_ppa_and_selfcorr_dedup(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [
        ("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"), ("f3", "MATRIX", "ds1"),
        ("f4", "MATRIX", "ds1"), ("f5", "MATRIX", "ds1"), ("f6", "MATRIX", "ds1"),
    ])

    q_set = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=6, truncation=0.03, simulation_mode="QUICK")
    f_set = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=6, truncation=0.03, simulation_mode="FULL")

    # Seed 1 existing FULL alpha with pnl seed=99
    pc.record_results(st, [
        SimResult(alpha_id="FULL_EXIST", expression="rank(f6)", settings=f_set, sharpe=2.0, fitness=1.5, margin_bps=25.0,
                  checks=[{"name": "LOW_SHARPE", "result": "PASS"}], pnl_series=_pnl(seed=99))
    ], dataset_id="ds1", cfg=CFG)

    # Seed 4 RA-passing QUICK_CANDIDATEs + 1 duplicate of FULL_EXIST + 1 PPA-only QUICK_CANDIDATE (Sharpe=1.35, FAIL)
    quick_results = [
        SimResult(alpha_id="Q1", expression="rank(f1)", settings=q_set, sharpe=1.8, fitness=1.2, margin_bps=25.0,
                  checks=[{"name": "LOW_SHARPE", "result": "PASS"}], pnl_series=_pnl(seed=1)),
        SimResult(alpha_id="Q2", expression="rank(f2)", settings=q_set, sharpe=1.75, fitness=1.15, margin_bps=25.0,
                  checks=[{"name": "LOW_SHARPE", "result": "PASS"}], pnl_series=_pnl(seed=2)),
        SimResult(alpha_id="Q3", expression="rank(f3)", settings=q_set, sharpe=1.7, fitness=1.1, margin_bps=25.0,
                  checks=[{"name": "LOW_SHARPE", "result": "PASS"}], pnl_series=_pnl(seed=3)),
        SimResult(alpha_id="Q4", expression="rank(f4)", settings=q_set, sharpe=1.65, fitness=1.05, margin_bps=25.0,
                  checks=[{"name": "LOW_SHARPE", "result": "PASS"}], pnl_series=_pnl(seed=4)),
        SimResult(alpha_id="Q_DUP", expression="rank(f5)", settings=q_set, sharpe=2.1, fitness=1.4, margin_bps=30.0,
                  checks=[{"name": "LOW_SHARPE", "result": "PASS"}], pnl_series=_pnl(seed=99)),
        SimResult(alpha_id="Q_PPA", expression="add(rank(f1), rank(f2))", settings=q_set, sharpe=1.35, fitness=0.80, margin_bps=20.0,
                  checks=[{"name": "LOW_SHARPE", "result": "FAIL"}], pnl_series=_pnl(seed=5)),
    ]
    pc.record_results(st, quick_results, dataset_id="ds1", cfg=CFG)

    strict = qp.promote_quick_candidates(st, region="DEU", delay=1, allow_ppa=False, cfg=CFG)
    assert strict["summary"]["batches"] == 1
    assert strict["summary"]["filtered_out"]["existing_corr"] == 1  # Q_DUP dropped
    assert strict["batches"][0]["settings"]["simulation_mode"] == "FULL"
    assert "Q_PPA" not in strict["batches"][0]["source_alpha_ids"]

    ppa = qp.promote_quick_candidates(st, region="DEU", delay=1, allow_ppa=True, cfg=CFG)
    assert ppa["summary"]["kept_candidates"] == 5  # Q1..Q4 + Q_PPA


def test_cli_compile_spec_quick_and_promote_quick_dry_run(tmp_path: Path) -> None:
    db = tmp_path / "cli.db"
    st = _mkdb(tmp_path, "cli.db")
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"), ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1"), ("f5", "MATRIX", "ds1")])

    spec_p = tmp_path / "spec.json"
    spec_p.write_text(json.dumps(_spec()), encoding="utf-8")
    wave_p = tmp_path / "wave.json"
    rc = harness_main(["compile-spec", "--dry-run", "--db-path", str(db), "--spec", str(spec_p), "--out", str(wave_p), "--sim-mode", "QUICK"])
    assert rc == 0
    batches = json.loads(wave_p.read_text(encoding="utf-8"))
    assert batches[0]["settings"]["simulation_mode"] == "QUICK"
    assert batches[0]["settings"]["visualization"] is False

    out_full = tmp_path / "full.json"
    rc2 = harness_main(["promote-quick", "--dry-run", "--db-path", str(db), "--region", "DEU", "--out", str(out_full), "--allow-ppa"])
    assert rc2 == 0
