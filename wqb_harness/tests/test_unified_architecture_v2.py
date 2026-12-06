"""Unified Single-Trunk Architecture v2 verification tests (all offline)."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.expression_gate import check_expression, enforce_expression_gate
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.wqb_adapter import parse_prod_corr_payload
from wqb_harness.pipelines import alpha_submitter as sub_mod
from wqb_harness.pipelines import wave_executor as we_mod
from wqb_harness.pipelines.auto_evolve_payout import (
    detect_atom_escape_datasets,
    evolve,
)
from wqb_harness.pipelines.enhancer import SimBudgetTracker
from wqb_harness.pipelines.final_auditor import FinalAuditorPipeline
from wqb_harness.pipelines.handoff import build_handoff_summary, format_handoff_md, write_handoff
from wqb_harness.pipelines.jobs import build_handlers
from wqb_harness.pipelines.payout_ranker import rank_payout
from wqb_harness.pipelines.planner import Planner
from wqb_harness.pipelines.quick_promoter import promote_quick_candidates
from wqb_harness.pipelines.scheduler import Scheduler
from wqb_harness.pipelines.seed_generator import compile_pending_seeds_to_wave
from wqb_harness.pipelines.settings_sweep import build_sweep_wave_to_file


def _cfg() -> dict[str, Any]:
    return load_settings()


def _mk_storage(tmp_path: Path, name: str = "test.db") -> StorageManager:
    return StorageManager(db_path=tmp_path / name, config=_cfg())


def _pnl_dict(days: int = 80, offset: float = 0.003) -> dict[str, float]:
    start = date(2024, 1, 1)
    cum = 0.0
    out: dict[str, float] = {}
    for i in range(days):
        cum += 0.01 * ((i % 7) - 3) + offset
        out[(start + timedelta(days=i)).isoformat()] = round(cum, 6)
    return out


def _seed_fields(
    st: StorageManager,
    fields: list[tuple[str, str, str]],
    *,
    region: str = "DEU",
    delay: int = 1,
    universe: str = "TOP500",
) -> None:
    by_ds: dict[str, list[dict[str, Any]]] = {}
    for fid, ftype, ds in fields:
        by_ds.setdefault(ds, []).append({"id": fid, "type": ftype, "description": fid, "coverage": 0.9})
    for ds, rows in by_ds.items():
        st.upsert_datafields_cache(
            region=region,
            delay=delay,
            universe=universe,
            dataset_id=ds,
            fields=rows,
            expected_count=len(rows),
        )


def test_lesson61_slot_routing_and_ast_repair(tmp_path: Path) -> None:
    st = _mk_storage(tmp_path)
    _seed_fields(st, [
        ("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"),
        ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1"),
    ])
    # Short D1 PURE_ATOM (<=8 ops and <=3 fields) violates Lesson 61
    res_short = check_expression(
        "ts_rank(f1, 20)", storage=st, region="DEU", delay=1, universe="TOP500", slot_type="PURE_ATOM",
    )
    assert not res_short.ok
    assert any("Lesson 61" in r for r in res_short.errors)

    # Rich D1 PURE_ATOM (>8 ops) passes Lesson 61
    rich_expr = (
        "add(ts_zscore(ts_rank(group_neutralize(ts_delta(f1, 5), sector), 20), 60), "
        "winsorize(ts_rank(ts_decay_linear(ts_mean(abs(f2), 10), 5), 20), std=3))"
    )
    res_rich = check_expression(
        rich_expr, storage=st, region="DEU", delay=1, universe="TOP500", slot_type="PURE_ATOM",
    )
    assert res_rich.ok, res_rich.errors

    # PPA rejects delay != 1
    res_ppa_d0 = check_expression(
        "ts_rank(f1, 20)", storage=st, region="DEU", delay=0, universe="TOP500", slot_type="PPA",
    )
    assert not res_ppa_d0.ok

    # PPA accepts delay=1 with <=8 ops and <=3 fields
    res_ppa_d1 = check_expression(
        "ts_rank(f1, 20)", storage=st, region="DEU", delay=1, universe="TOP500", slot_type="PPA",
    )
    assert res_ppa_d1.ok, res_ppa_d1.errors

    # AST repair forwarding via enforce_expression_gate
    accepted, results = enforce_expression_gate(
        ["rank(f1) + rank(f2)"], storage=st, region="DEU", delay=1,
    )
    assert len(accepted) == 1
    assert results[0].repaired_expression == accepted[0]


def test_empty_prod_corr_raises_value_error() -> None:
    with pytest.raises(ValueError):
        parse_prod_corr_payload({})
    with pytest.raises(ValueError):
        parse_prod_corr_payload(float("nan"))
    with pytest.raises(ValueError):
        parse_prod_corr_payload({"schema": {"max": None}, "records": []})
    assert parse_prod_corr_payload({"max": 0.0}) == 0.0


def test_dataset_snapshots_completeness_guard(tmp_path: Path) -> None:
    st = _mk_storage(tmp_path)
    st.upsert_datafields_cache(
        region="DEU",
        delay=1,
        universe="TOP500",
        dataset_id="ds_inc",
        fields=[{"id": "f1", "type": "MATRIX"}],
        expected_count=10,
    )
    assert st.get_cached_datafields(region="DEU", delay=1, universe="TOP500", dataset_id="ds_inc", require_complete=True) == []
    assert len(st.get_cached_datafields(region="DEU", delay=1, universe="TOP500", dataset_id="ds_inc", require_complete=False)) == 1


def test_payout_ranker_region_isolation_and_wf01_demotion(tmp_path: Path) -> None:
    st = _mk_storage(tmp_path)
    pnl = _pnl_dict(60)
    st.upsert_os_alpha_pnl(
        alpha_id="USA_OS_1",
        region="USA",
        universe="TOP3000",
        delay=1,
        expression="rank(f1)",
        submitted_at="2025-01-01T00:00:00Z",
        pnl_series=pnl,
        alpha_type="REGULAR",
    )

    s_full = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=6, truncation=0.03)
    st.record_sim_result(
        SimResult(
            alpha_id="DEU_GOOD",
            expression="ts_rank(f1, 20)",
            settings=s_full,
            sharpe=2.1,
            fitness=1.5,
            turnover=0.25,
            margin_bps=20.0,
            checks=[{"name": "IS_LADDER_SHARPE", "result": "PASS"}],
            yearly_stats=[{"year": 2023, "sharpe": 2.0, "pnl": 100.0}],
            pnl_series=pnl,
        ),
        dataset_id="ds1",
        fail_ra_count=0,
        status="PENDING_REVIEW",
        tier=0,
        prod_corr=0.45,
    )
    with st._connect() as conn:
        conn.execute(
            "UPDATE alphas_record SET review_json = ?, self_corr = 0.1 WHERE alpha_id = 'DEU_GOOD'",
            (json.dumps({"verdict": "PASS"}),),
        )

    st.record_sim_result(
        SimResult(
            alpha_id="DEU_DEAD",
            expression="ts_rank(f2, 20)",
            settings=s_full,
            sharpe=3.0,
            fitness=2.0,
            turnover=0.0,
            margin_bps=30.0,
            checks=[{"name": "INVESTABILITY_CONSTRAINED", "result": "FAIL"}],
            pnl_series=pnl,
        ),
        dataset_id="ds1",
        fail_ra_count=0,
        status="PROMISING",
        tier=0,
        prod_corr=0.20,
    )

    rep = rank_payout(st, region="DEU", cfg=_cfg(), require_audited=True)
    assert rep["tier_a_count"] == 1
    assert len(rep["selected"]) == 1
    assert rep["selected"][0]["alpha_id"] == "DEU_GOOD"
    assert rep["selected"][0]["max_os_corr"] is None
    assert all(r["alpha_id"] != "DEU_DEAD" for r in rep["selected"])


class _FakeHTTP:
    def request(self, *_: Any, **__: Any) -> None:
        return None


class _TrunkFakeAdapter:
    http = _FakeHTTP()

    def __init__(self, pnl: dict[str, float]) -> None:
        self.pnl = pnl
        self.pnl_by_id: dict[str, dict[str, float]] = {}
        self.submitted_exprs: list[str] = []
        self.patched: list[tuple[str, str | None]] = []

    def _ensure_session(self) -> None:
        return None

    def submit_multi_simulation(self, exprs: list[str], settings: SimSettings, **_: Any) -> list[SimResult]:
        mode = settings.simulation_mode
        out: list[SimResult] = []
        start = date(2024, 1, 1)
        for idx, expr in enumerate(exprs):
            self.submitted_exprs.append(expr)
            # Distinct orthogonal PnL per slot so GM 3-channel SelfCorr dedup keeps all 4
            cum = 0.0
            slot_pnl: dict[str, float] = {}
            import math
            for d in range(300):
                cum += 0.01 * math.sin((d + 1) * (idx + 1) * 0.9) + 0.002
                slot_pnl[(start + timedelta(days=d)).isoformat()] = round(cum, 6)
            aid = f"{mode}_{idx}"
            self.pnl_by_id[aid] = slot_pnl
            out.append(
                SimResult(
                    alpha_id=aid,
                    expression=expr,
                    settings=settings,
                    sharpe=2.3,
                    fitness=1.5,
                    turnover=0.25,
                    margin_bps=22.0,
                    checks=[{"name": "IS_LADDER_SHARPE", "result": "PASS"}],
                    pnl_series=slot_pnl,
                )
            )
        return out

    def submit_single_simulation(self, candidate: Any) -> SimResult:
        return SimResult(
            alpha_id="FLIP_CHECK",
            expression=candidate.expression,
            settings=candidate.settings,
            sharpe=-2.0,
            fitness=1.3,
            turnover=0.25,
            margin_bps=20.0,
            checks=[{"name": "IS_LADDER_SHARPE", "result": "PASS"}],
            pnl_series=self.pnl,
        )

    def get_alpha_pnl(self, alpha_id: str) -> dict[str, float]:
        return self.pnl_by_id.get(alpha_id, self.pnl)

    def get_prod_corr(self, alpha_id: str) -> float:
        return 0.35

    def check_prod_correlation(self, alpha_id: str) -> float:
        return 0.35

    def get_simulation_result_json(self, alpha_id: str) -> dict[str, Any]:
        return {
            "id": alpha_id,
            "is": {"checks": [{"name": "IS_LADDER_SHARPE", "result": "PASS"}]},
        }

    def set_alpha_properties(self, alpha_id: str, *, regular_desc: str | None = None, **_: Any) -> dict[str, Any]:
        self.patched.append((alpha_id, regular_desc))
        return {"id": alpha_id}


class _DummyLLM:
    def generate_structured(self, task: str, system: str, user: str, schema: Any, **_: Any) -> Any:
        return schema(
            economic_explanation="Mean reversion of short-horizon factor dislocations.",
            high_value_meaning="Positive values signal undervalued firms with improving momentum.",
            long_short_rationale="Long high-ranked normalized changes, short low-ranked names.",
            counter_arguments_and_risks=[
                "Regime shift during macro shocks",
                "Liquidity compression in small caps",
            ],
            verdict="RECOMMEND",
            platform_description="Idea: mean reversion; Rationale for data used: clean factor; Rationale for operators used: ts_rank.",
        )


def test_full_single_trunk_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    st = _mk_storage(tmp_path)
    _seed_fields(st, [
        ("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"),
        ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1"),
    ])
    st.upsert_os_alpha_pnl(
        alpha_id="DEU_OS_BASE",
        region="DEU",
        universe="TOP500",
        delay=1,
        expression="rank(f4)",
        submitted_at="2024-01-01T00:00:00Z",
        pnl_series=_pnl_dict(300, offset=0.001),
        alpha_type="REGULAR",
    )
    pnl = _pnl_dict(80)
    adapter = _TrunkFakeAdapter(pnl)
    base_cfg = _cfg()
    cfg = {
        **base_cfg,
        # This test exercises the full trunk (promote/audit/score), not the
        # self-corr gate. Keep the historical 0.60 OS-dedup ceiling here so the
        # 4 distinct fixture candidates all reach PROMISING; the production
        # single-source limit is 0.50 and is covered in test_gates.py.
        "correlation": {**base_cfg.get("correlation", {}), "self_corr_max": 0.60},
        "portfolio_objective": {
            **base_cfg.get("portfolio_objective", {}),
            "min_delta_for_review": -1.0,
        },
    }
    monkeypatch.setattr(we_mod, "make_storage_and_adapter", lambda cfg, dry_run, db_path=None: (st, adapter))

    with st._connect() as conn:
        for i in range(1, 5):
            expr = f"add(ts_rank(ts_zscore(ts_delta(f{i}, 5), 20), 60), ts_rank(ts_mean(f{i}, 10), 20))"
            conn.execute(
                """
                INSERT INTO seed_signals (region, delay, universe, category, dataset_id, expression, hypothesis, fields_json, status)
                VALUES ('DEU', 1, 'TOP500', 'model', 'ds1', ?, 'test hyp', ?, 'PENDING')
                """,
                (expr, json.dumps([f"f{i}"])),
            )

    # 1. compile-seeds -> QUICK
    wave_q = compile_pending_seeds_to_wave(
        st, region="DEU", delay=1, universe="TOP500", dataset_id="ds1", sim_mode="QUICK", cfg=cfg,
    )
    assert len(wave_q["batches"]) == 1
    res_q = we_mod.run_wave_batches(
        wave_q["batches"], dry_run=False, db_path=st.db_path, config=cfg, global_slots=0,
    )
    assert res_q["sims"] == 4
    assert len(adapter.submitted_exprs) == 4

    # 2. promote-quick -> FULL -> PROMISING (with dsr + score + fam)
    wave_f = promote_quick_candidates(st, region="DEU", delay=1, cfg=cfg)
    assert len(wave_f["batches"]) == 1
    res_f = we_mod.run_wave_batches(
        wave_f["batches"], dry_run=False, db_path=st.db_path, config=cfg, global_slots=0,
    )
    assert res_f["zero_fail"] == 4

    with st._connect() as conn:
        rows = conn.execute(
            "SELECT alpha_id, status, dsr, portfolio_score, family_id FROM alphas_record WHERE status = 'PROMISING'"
        ).fetchall()
    assert len(rows) == 4
    assert all(r[2] is not None and r[3] is not None and str(r[4]).startswith("fam:ds1:") for r in rows)

    # 3. FinalAuditor -> PENDING_REVIEW
    auditor = FinalAuditorPipeline(adapter, st, _DummyLLM(), config=cfg, reports_dir=tmp_path / "reports")
    audit_rep = auditor.run("DEU", "ds1", SimBudgetTracker(max_sims=12), dry_run=False)
    assert audit_rep.reviewed_by_ai >= 1

    with st._connect() as conn:
        rev_row = conn.execute(
            "SELECT alpha_id FROM alphas_record WHERE status = 'PENDING_REVIEW' LIMIT 1"
        ).fetchone()
    assert rev_row is not None
    aid = rev_row[0]

    # A2: a ProdCorr is only evidence inside its TTL, so stamp the measurement time
    # exactly as prodcorr-daemon does before the submit preflight re-checks freshness.
    from wqb_harness.core.corr_policy import pc_hard_max
    from datetime import datetime, timezone

    with st._connect() as conn:
        conn.execute(
            "UPDATE alphas_record SET prod_corr = ?, prod_corr_at = ? WHERE alpha_id = ?",
            (min(0.35, pc_hard_max(cfg) - 0.05), datetime.now(timezone.utc).isoformat(), aid),
        )

    # 4. submit_authorized_alphas -> APPROVED + regular.description PATCH
    monkeypatch.setattr(
        sub_mod,
        "get_simulation_result_json",
        lambda _http, alpha_id: adapter.get_simulation_result_json(alpha_id),
    )
    monkeypatch.setattr(
        sub_mod,
        "set_alpha_properties",
        lambda _http, alpha_id, regular_desc=None, **_: adapter.set_alpha_properties(alpha_id, regular_desc=regular_desc),
    )
    monkeypatch.setattr(
        sub_mod,
        "submit_alpha_request",
        lambda http, alpha_id: {"alpha_id": alpha_id, "http_status": 201, "payload": {"status": "ACTIVE"}},
    )
    from wqb_harness.pipelines.verify_active import VerifyResult
    monkeypatch.setattr(
        sub_mod,
        "verify_alpha",
        lambda _adp, alpha_id: VerifyResult(alpha_id=alpha_id, platform_status="ACTIVE", is_active=True),
    )

    desc = "Idea: test; Rationale for data used: ds1; Rationale for operators used: ts_rank"
    outcomes = sub_mod.submit_authorized_alphas(
        adapter,
        st,
        [aid],
        authorized=True,
        allow_ppa_route=True,
        description=desc,
        cfg=cfg,
    )
    assert len(outcomes) == 1
    assert outcomes[0].verified_active
    assert (aid, desc) in adapter.patched
    with st._connect() as conn:
        st_after = conn.execute("SELECT status FROM alphas_record WHERE alpha_id = ?", (aid,)).fetchone()[0]
    assert st_after == "APPROVED"


def test_cross_axis_settings_sweep_lock_forward(tmp_path: Path) -> None:
    st = _mk_storage(tmp_path)
    _seed_fields(st, [
        ("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"),
        ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1"),
    ], universe="TOP500")
    s_u = SimSettings(region="DEU", universe="TOP200", delay=1, neutralization="SUBINDUSTRY", decay=6, truncation=0.03)
    start = date(2024, 1, 1)
    import math
    for idx in range(1, 5):
        cum = 0.0
        p_dict: dict[str, float] = {}
        for d in range(80):
            cum += 0.01 * math.cos((d + 1) * idx * 0.85) + 0.002
            p_dict[(start + timedelta(days=d)).isoformat()] = round(cum, 6)
        st.record_sim_result(
            SimResult(
                alpha_id=f"A_U_{idx}",
                expression=f"ts_rank(f{idx}, 20)",
                settings=s_u,
                sharpe=2.5 - 0.1 * idx,
                fitness=1.5,
                turnover=0.2,
                margin_bps=20.0,
                checks=[{"name": "IS_LADDER_SHARPE", "result": "PASS"}],
                pnl_series=p_dict,
            ),
            dataset_id="ds1",
            fail_ra_count=0,
            status="PROMISING",
            tier=0,
        )
    state_file = tmp_path / "sweep_state.json"
    out_d = tmp_path / "sweep_decay.json"
    res = build_sweep_wave_to_file(
        st, out_path=out_d, region="DEU", delay=1, dataset_id="ds1",
        axis="decay", state_path=state_file, cfg=_cfg(),
    )
    assert res["batches"]
    assert res["batches"][0]["settings"]["universe"] == "TOP200"
    assert res["batches"][0]["settings"]["neutralization"] == "SUBINDUSTRY"


def test_atom_escape_two_batch_rule(tmp_path: Path) -> None:
    st = _mk_storage(tmp_path)
    _seed_fields(st, [
        ("f1", "MATRIX", "ds_stuck"), ("f2", "MATRIX", "ds_stuck"),
        ("f3", "MATRIX", "ds_other"), ("f4", "MATRIX", "ds_other"),
    ])
    s = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=6, truncation=0.03)
    for i in range(8):
        st.record_sim_result(
            SimResult(
                alpha_id=f"STUCK_{i}",
                expression=f"ts_rank(f1, {10 + i})",
                settings=s,
                sharpe=1.2,
                fitness=0.7,
                turnover=0.3,
                margin_bps=10.0,
                checks=[{"name": "LOW_SHARPE", "result": "FAIL"}],
            ),
            dataset_id="ds_stuck",
            fail_ra_count=1,
            status="SIMULATED",
            tier=2,
        )
    escape = detect_atom_escape_datasets(st, region="DEU")
    assert "ds_stuck" in escape

    wave = evolve(st, region="DEU", enable_rules=("A", "B"), auto_escape_atom=True, cfg=_cfg())
    assert "ds_stuck" in wave["summary"]["atom_escape_datasets"]


def test_allocator_planner_jobs_and_handoff(tmp_path: Path) -> None:
    st = _mk_storage(tmp_path)
    cfg = _cfg()
    sched = Scheduler(
        st,
        cfg,
        adapter_factory=lambda: None,
        llm_factory=lambda: None,
        stop_file=tmp_path / "STOP",
    )

    st.record_sim_result(
        SimResult(
            alpha_id="PROM_1",
            expression="ts_rank(f1, 20)",
            settings=SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=6, truncation=0.03),
            sharpe=2.0,
            fitness=1.3,
            turnover=0.2,
            margin_bps=20.0,
            checks=[{"name": "IS_LADDER_SHARPE", "result": "PASS"}],
        ),
        dataset_id="model109",
        fail_ra_count=0,
        status="PROMISING",
        tier=0,
    )

    handlers = build_handlers(
        adapter_factory=lambda: None,
        llm_factory=lambda: None,
        cfg=cfg,
        storage=st,
        dry_run=True,
    )
    assert "symptom_optimize" in handlers
    assert "final_audit" in handlers

    planner = Planner(sched, cfg)
    planner.tick()
    with st._connect() as conn:
        job_types = {r[0] for r in conn.execute("SELECT job_type FROM job_queue").fetchall()}
    assert "final_audit" in job_types
    assert "seed_gen" in job_types

    summary = build_handoff_summary(st, region="DEU", delay=1, cfg=cfg)
    assert summary["atom_recovery_priority"] is True
    assert summary["funnel_counts"]["PROMISING"] == 1
    assert len(summary["slot_recommendations"]) == 4
    md = format_handoff_md(summary)
    assert "ATOM_RECOVERY_PRIORITY" in md
    w_res = write_handoff(st, out_path=tmp_path / "HANDOFF.md", region="DEU", delay=1, cfg=cfg)
    assert Path(w_res["handoff_path"]).exists()
