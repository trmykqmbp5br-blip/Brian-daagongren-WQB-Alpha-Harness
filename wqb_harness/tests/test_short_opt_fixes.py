"""Regression tests for 短优化.md bug fixes, D:\打工人 methodology alignment & Quick->Full seam."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core.brain_api import get_prod_corr
from wqb_harness.core.config import load_settings
from wqb_harness.core.kb_store import KBStore, normalize_symptom_code
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange, TaskResultValidationError
from wqb_harness.pipelines import auto_evolve_payout as aep
from wqb_harness.pipelines import orchestrator as orch
from wqb_harness.pipelines import payout_common as pc
from wqb_harness.pipelines import quick_promoter as qp
from wqb_harness.pipelines import wave_executor as we
from wqb_harness.tests.test_payout_workflow import CFG, _mkdb, _pnl, _seed_fields


def test_symptom_alias_normalization_and_kb_retrieval() -> None:
    assert normalize_symptom_code("HIGH_PROD_CORR") == "PROD_CORRELATION"
    assert normalize_symptom_code("IS_LADDER_SHARPE") == "IS_LADDER_SHARPE"

    cfg = load_settings()
    kb = KBStore(config=cfg)

    pc_res = kb.retrieve_for_symptom(region="DEU", category="model", symptom="HIGH_PROD_CORR")
    assert pc_res.layer1_hits >= 2
    pc_ids = {p.prescription_id for p in pc_res.prescriptions}
    assert {"DT-WQR-013", "DT-WQR-014"}.issubset(pc_ids)
    assert "DT-WQR-011" not in pc_ids

    lad_res = kb.retrieve_for_symptom(region="DEU", category="model", symptom="IS_LADDER_SHARPE")
    assert lad_res.layer1_hits >= 2
    lad_ids = {p.prescription_id for p in lad_res.prescriptions}
    assert {"DT-WQR-015", "DT-WQR-016"}.issubset(lad_ids)
    assert "DT-WQR-011" not in lad_ids


def test_90d_field_ban_scoping_by_delay_and_megafusion(tmp_path: Path) -> None:
    st = _mkdb(tmp_path, "ban.db")
    fields_list = [("f_focus", "MATRIX", "ds1"), ("f_other", "MATRIX", "ds1")] + [
        (f"mega_{i}", "MATRIX", "ds1") for i in range(9)
    ]
    _seed_fields(st, fields_list)
    st.upsert_datafields_cache(
        region="DEU",
        delay=0,
        universe="TOP500",
        dataset_id="ds1",
        fields=[{"id": fid, "type": ftype, "description": fid} for fid, ftype, _ in fields_list],
    )
    now_iso = datetime.now(timezone.utc).isoformat()

    # 1. Focused 2-field submission on D1 bans on D1 (and when delay=None), but allows D0 as seen_field
    st.record_submitted_field_usage(
        region="DEU", field_ids=["f_focus", "f_other"], alpha_id="FOCUSED_D1", submitted_at=now_iso, delay=1
    )
    assert not st.check_fields_allowed(["f_focus"], region="DEU", delay=1)["allowed"]
    assert not st.check_fields_allowed(["f_focus"], region="DEU")["allowed"]
    d0_check = st.check_fields_allowed(["f_focus"], region="DEU", delay=0)
    assert d0_check["allowed"]
    assert d0_check["uses_seen_field"]

    # 2. 9-field mega-fusion on D1 dilutes ban weight -> seen_fields (not banned_90d) on D1 & D0
    st.record_submitted_field_usage(
        region="DEU",
        field_ids=[f"mega_{i}" for i in range(9)],
        alpha_id="MEGA_D1",
        submitted_at=now_iso,
        delay=1,
    )
    mega_d1 = st.check_fields_allowed(["mega_0"], region="DEU", delay=1)
    assert mega_d1["allowed"]
    assert mega_d1["uses_seen_field"]
    assert "mega_0" in mega_d1["seen_fields"]

    mega_d0 = st.check_fields_allowed(["mega_0"], region="DEU", delay=0)
    assert mega_d0["allowed"]
    assert mega_d0["uses_seen_field"]

    # 3. promote_quick_candidates: unsubmitted D1 FULL does NOT block D0 Quick;
    #    same-delay D0 FULL (>0.80) and APPROVED OS (>0.60 or >0.40 on same-delay focused seen field) DO block.
    f_set_d1 = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=0, truncation=0.03, simulation_mode="FULL")
    f_set_d0 = SimSettings(region="DEU", universe="TOP500", delay=0, neutralization="INDUSTRY", decay=0, truncation=0.03, simulation_mode="FULL")
    q_set_d0 = SimSettings(region="DEU", universe="TOP500", delay=0, neutralization="INDUSTRY", decay=0, truncation=0.03, simulation_mode="QUICK")

    # Unsubmitted D1 FULL with seed=88 must NOT block D0 candidate with seed=88
    pc.record_results(
        st,
        [SimResult(alpha_id="TRIAL_D1", expression="rank(mega_2)", settings=f_set_d1, sharpe=2.1, fitness=1.5, margin_bps=25.0, checks=[{"name": "LOW_SHARPE", "result": "PASS"}], pnl_series=_pnl(seed=88))],
        dataset_id="ds1",
        cfg=CFG,
    )
    # Same-delay D0 FULL with seed=77 (>0.80) blocks Q_D0_DUP
    pc.record_results(
        st,
        [SimResult(alpha_id="TRIAL_D0", expression="rank(mega_1)", settings=f_set_d0, sharpe=2.1, fitness=1.5, margin_bps=25.0, checks=[{"name": "LOW_SHARPE", "result": "PASS"}], pnl_series=_pnl(seed=77))],
        dataset_id="ds1",
        cfg=CFG,
    )
    pc.record_results(
        st,
        [
            SimResult(alpha_id="Q_D0_DUP", expression="rank(mega_0)", settings=q_set_d0, sharpe=2.0, fitness=2.0, margin_bps=25.0, checks=[{"name": "LOW_SHARPE", "result": "PASS"}], pnl_series=_pnl(seed=77)),
            SimResult(alpha_id="Q_D0_OK", expression="rank(mega_3)", settings=q_set_d0, sharpe=2.0, fitness=2.0, margin_bps=25.0, checks=[{"name": "LOW_SHARPE", "result": "PASS"}], pnl_series=_pnl(seed=88)),
        ],
        dataset_id="ds1",
        cfg=CFG,
    )
    res = qp.promote_quick_candidates(st, region="DEU", delay=0, cfg=CFG)
    assert res["summary"]["filtered_out"]["existing_corr"] == 1
    assert res["summary"]["kept_candidates"] == 1


def test_promote_quick_translate_coalesce_carry_and_source_transition(tmp_path: Path, monkeypatch) -> None:
    st = _mkdb(tmp_path, "seam.db")
    _seed_fields(st, [(f"f{i}", "MATRIX", "ds1") for i in range(1, 10)])
    st.upsert_datafields_cache(
        region="DEU",
        delay=0,
        universe="TOP500",
        dataset_id="ds1",
        fields=[{"id": f"f{i}", "type": "MATRIX", "description": f"f{i}"} for i in range(1, 10)],
    )

    # D0 candidate with Quick LOW_SHARPE limit=2.69, Sharpe=2.0, Fitness=2.1, 2Y=0.90 -> translates & passes!
    s_d0_a = SimSettings(region="DEU", universe="TOP500", delay=0, neutralization="INDUSTRY", decay=0, truncation=0.03, simulation_mode="QUICK")
    s_d0_b = SimSettings(region="DEU", universe="TOP500", delay=0, neutralization="INDUSTRY", decay=6, truncation=0.08, simulation_mode="QUICK")
    s_d0_c = SimSettings(region="DEU", universe="TOP500", delay=0, neutralization="INDUSTRY", decay=12, truncation=0.03, simulation_mode="QUICK")
    s_d0_d = SimSettings(region="DEU", universe="TOP500", delay=0, neutralization="INDUSTRY", decay=3, truncation=0.08, simulation_mode="QUICK")

    translated_checks = [
        {"name": "LOW_SHARPE", "result": "FAIL", "limit": 2.69, "value": 2.0},
        {"name": "LOW_2Y_SHARPE", "result": "FAIL", "limit": 2.69, "value": 0.90},
    ]
    bad_conc_checks = [
        {"name": "CONCENTRATED_WEIGHT", "result": "FAIL", "limit": 0.1, "value": 0.45},
    ]
    bad_2y_checks = [
        {"name": "LOW_SHARPE", "result": "FAIL", "limit": 2.69, "value": 2.0},
        {"name": "LOW_2Y_SHARPE", "result": "FAIL", "limit": 2.69, "value": 0.30},
    ]

    pc.record_results(
        st,
        [
            SimResult(alpha_id="D0_1", expression="rank(f1)", settings=s_d0_a, sharpe=2.05, fitness=2.1, margin_bps=26.0, checks=translated_checks, pnl_series=_pnl(seed=11)),
            SimResult(alpha_id="D0_2", expression="rank(f2)", settings=s_d0_b, sharpe=2.00, fitness=2.0, margin_bps=25.0, checks=translated_checks, pnl_series=_pnl(seed=12)),
            SimResult(alpha_id="D0_3", expression="rank(f3)", settings=s_d0_c, sharpe=1.95, fitness=1.9, margin_bps=24.0, checks=translated_checks, pnl_series=_pnl(seed=13)),
            SimResult(alpha_id="D0_4", expression="rank(f4)", settings=s_d0_d, sharpe=1.90, fitness=1.8, margin_bps=23.0, checks=translated_checks, pnl_series=_pnl(seed=14)),
            SimResult(alpha_id="D0_5_CARRY", expression="rank(f5)", settings=s_d0_d, sharpe=1.88, fitness=1.7, margin_bps=22.0, checks=translated_checks, pnl_series=_pnl(seed=15)),
            SimResult(alpha_id="D0_BAD_CONC", expression="rank(f6)", settings=s_d0_a, sharpe=2.20, fitness=2.2, margin_bps=28.0, checks=bad_conc_checks, pnl_series=_pnl(seed=16)),
            SimResult(alpha_id="D0_BAD_2Y", expression="rank(f7)", settings=s_d0_a, sharpe=2.10, fitness=2.1, margin_bps=27.0, checks=bad_2y_checks, pnl_series=_pnl(seed=17)),
        ],
        dataset_id="ds1",
        cfg=CFG,
    )

    # Orchestrator called with delay=1 discovers promotable delay=0 QUICK_CANDIDATEs
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=CFG)
    act = orch.compute_next_action(st, ex, region="DEU", delay=1, universe="TOP500", dataset_id="ds1", cfg=CFG)
    assert act["stage"] == "PROMOTE_QUICK"
    assert act["promote_delay"] == 0

    carry_p = tmp_path / "carry.json"
    prom = qp.promote_quick_candidates(st, region="DEU", delay=-1, carry_path=carry_p, cfg=CFG)
    # Elastic batching: D0_4 + D0_5 share identical settings and now form a legal
    # 2-expression batch of their own; the three remaining singletons are coalesced
    # into one soft-aligned batch. Nothing is left to carry forward.
    assert prom["summary"]["batches"] == 2
    assert prom["summary"]["coalesced_batches"] == 1
    assert prom["summary"]["carry_saved"] == 0
    assert prom["summary"]["total_sims"] == 5
    assert prom["summary"]["filtered_out"]["hard_structural_fail"] == 1
    assert prom["summary"]["filtered_out"]["ra_or_margin"] == 1

    # Running FULL wave transitions consumed coalesced source rows to QUICK_PROMOTED
    class _FullMockAdapter:
        def submit_multi_simulation(self, exprs, settings, **kwargs):
            return [
                SimResult(
                    alpha_id=f"FULL_P_{i}",
                    expression=e,
                    settings=settings,
                    sharpe=2.0,
                    fitness=1.5,
                    margin_bps=25.0,
                    checks=[{"name": "LOW_SHARPE", "result": "PASS"}],
                    pnl_series=_pnl(seed=30 + i),
                )
                for i, e in enumerate(exprs)
            ]

    monkeypatch.setattr(we, "make_storage_and_adapter", lambda cfg, dry_run, db_path=None: (st, _FullMockAdapter()))
    res_f = we.run_wave_batches(prom["batches"], dry_run=False, db_path=st.db_path, config=CFG, global_slots=0)
    assert res_f["sims"] == 5

    with st._connect() as conn:
        statuses = dict(
            conn.execute(
                "SELECT alpha_id, status FROM alphas_record WHERE expression IN ('rank(f1)','rank(f2)','rank(f3)','rank(f4)')"
            ).fetchall()
        )
        promoted_cnt = conn.execute("SELECT COUNT(*) FROM alphas_record WHERE status = 'QUICK_PROMOTED'").fetchone()[0]
    assert promoted_cnt >= 2  # coalesced source rows transition to QUICK_PROMOTED
    assert not any(v in {"QUICK_CANDIDATE", "QUICK_SIMULATED"} for v in statuses.values())

    # When remaining QUICK_CANDIDATEs >= 4 but 0 are promotable, orchestrator must NOT deadlock on PROMOTE_QUICK
    st_dead = _mkdb(tmp_path, "no_deadlock.db")
    _seed_fields(st_dead, [(f"f{i}", "MATRIX", "ds1") for i in range(1, 6)])
    st_dead.upsert_datafields_cache(
        region="DEU",
        delay=0,
        universe="TOP500",
        dataset_id="ds1",
        fields=[{"id": f"f{i}", "type": "MATRIX", "description": f"f{i}"} for i in range(1, 6)],
    )
    for i in range(1, 6):
        st_dead.record_sim_result(
            SimResult(
                alpha_id=f"BAD_{i}", expression=f"rank(f{i})", settings=s_d0_a,
                sharpe=2.0, fitness=2.0, margin_bps=25.0, checks=bad_conc_checks, pnl_series=_pnl(seed=40 + i),
            ),
            dataset_id="ds1", fail_ra_count=1, status="QUICK_CANDIDATE", tier=1,
        )
    act_nd = orch.compute_next_action(st_dead, ex, region="DEU", delay=1, universe="TOP500", dataset_id="ds1", cfg=CFG)
    assert act_nd["stage"] != "PROMOTE_QUICK"
    assert "unpromotable_quick_summary" in act_nd


def test_station2_dead_alpha_filter_round_cap_and_stage_a_guard(tmp_path: Path) -> None:
    st = _mkdb(tmp_path, "station2.db")
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1")])
    s = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=6, truncation=0.03)

    # Degenerate 88GjnAlv-like alpha (long_count=0, short_count=0, sharpe=7.62)
    st.record_sim_result(
        SimResult(
            alpha_id="88GjnAlv", expression="sign(ts_mean(rank(f1), 5))", settings=s,
            sharpe=7.62, fitness=18.24, margin_bps=114.0, long_count=0, short_count=0,
            checks=[{"name": "CONCENTRATED_WEIGHT", "result": "FAIL"}], pnl_series=_pnl(seed=1),
        ),
        dataset_id="ds1", fail_ra_count=3, status="SIMULATED", tier=1,
    )
    # Valid Stage-A mother (sharpe=1.45, fitness=0.80 -> Stage-A finetune forbidden)
    st.record_sim_result(
        SimResult(
            alpha_id="M_VALID", expression="ts_rank(f1, 20)", settings=s,
            sharpe=1.45, fitness=0.80, margin_bps=20.0, long_count=150, short_count=150,
            checks=[{"name": "LOW_FITNESS", "result": "FAIL"}], pnl_series=_pnl(seed=2),
        ),
        dataset_id="ds1", fail_ra_count=1, status="SIMULATED", tier=1,
    )

    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=CFG)
    kb = KBStore(config=CFG)
    tp = aep.prepare_evolve_task(st, kb, ex, region="DEU", delay=1, cfg=CFG, dry_run=True)
    assert tp is not None
    env = ex.load_envelope(tp)
    mother_ids = [m["alpha_id"] for m in env.payload["mothers"]]
    assert "88GjnAlv" not in mother_ids
    assert "M_VALID" in mother_ids
    bench_ids = [b["alpha_id"] for b in env.payload["evolution_benchmarks"]["top_benchmarks"]]
    assert "88GjnAlv" not in bench_ids
    assert "failure_attribution" in env.payload["mothers"][0]

    # Pure numeric parameter tweak on Stage-A mother must be rejected by ingest_evolve_task
    bad_res = {
        "envelope_sha256": env.envelope_sha256,
        "pair_decisions": [],
        "parent_prescriptions": [
            {
                "parent_alpha_id": "M_VALID",
                "slots": [
                    {"slot_index": 1, "slot_type": "convergent", "prescription_id": env.payload["mothers"][0]["allowed_prescription_ids"][0], "tactic_signature": "t1", "expression": "ts_rank(f1, 40)", "rationale": "Numeric tweak only"},
                    {"slot_index": 2, "slot_type": "convergent", "prescription_id": env.payload["mothers"][0]["allowed_prescription_ids"][0], "tactic_signature": "t2", "expression": "winsorize(ts_rank(f1, 20), std=3)", "rationale": "Structural upgrade"},
                    {"slot_index": 3, "slot_type": "exploration", "prescription_id": None, "tactic_signature": "t3", "expression": "quantile(ts_rank(f1, 20), driver='gaussian')", "rationale": "Structural exploration"},
                    {"slot_index": 4, "slot_type": "exploration", "prescription_id": None, "tactic_signature": "t4", "expression": "group_rank(ts_rank(f1, 20), subindustry)", "rationale": "Exploration"},
                ],
            }
        ],
    }
    res_p = tmp_path / "bad_evolve_res.json"
    res_p.write_text(json.dumps(bad_res), encoding="utf-8")
    with pytest.raises(TaskResultValidationError, match="optimization_guard"):
        aep.ingest_evolve_task(st, kb, ex, result_path=res_p, out_wave_path=tmp_path / "out.json", task_path=tp, cfg=CFG)

    # Record 1 failed optimization round for M_VALID -> per-parent 1-round cap skips M_VALID on next prepare_evolve_task
    st.record_optimization_run(
        task_id="prev_task", region="DEU", category="ds1", dataset_id="ds1",
        parent_alpha_id="M_VALID", symptom_code="LOW_FITNESS", slot_index=1, slot_type="convergent",
        prescription_id="DT-WQR-004", tactic_signature="t2", child_expression="winsorize(ts_rank(f1, 20), std=3)",
        child_alpha_id="C_FAIL", parent_sharpe=1.45, child_sharpe=1.30,
        parent_margin_bps=20.0, child_margin_bps=18.0,
        parent_fail_ra_count=1, child_fail_ra_count=1,
        parent_self_corr=None, child_self_corr=None,
        delta_gate_passed=False, distilled=False,
    )
    tp2 = aep.prepare_evolve_task(st, kb, ex, region="DEU", delay=1, cfg=CFG, dry_run=True)
    if tp2 is not None:
        env2 = ex.load_envelope(tp2)
        assert "M_VALID" not in [m["alpha_id"] for m in env2.payload["mothers"]]


def test_get_prod_corr_retries_transient_empty_payload() -> None:
    class _Resp:
        def __init__(self, status_code: int, body: dict[str, Any]) -> None:
            self.status_code = status_code
            self.text = json.dumps(body)
            self.headers: dict[str, str] = {}
            self._body = body

        def json(self) -> dict[str, Any]:
            return self._body

    responses = [
        _Resp(200, {}),
        _Resp(200, {"records": []}),
        _Resp(202, {"records": []}),
        _Resp(200, {"max": 0.42}),
    ]
    sleeps: list[float] = []

    class _FakeHttp:
        def _sleep(self, secs: float) -> None:
            sleeps.append(secs)

        def poll(self, url: str, *, max_wait_s: float, done: Any) -> _Resp:
            return responses.pop(0)

    # Revision 3: the retry budget is TIME-based (max_retries/retry_delay_s are gone).
    # 202 -> empty -> valid must still converge, and it must back off between tries.
    out = get_prod_corr(_FakeHttp(), "A123", max_wait_s=120.0)
    assert out == {"max": 0.42}
    assert len(sleeps) == 3
    # The backoff curve is 3s -> 5s -> 8s -> 10s (then flat), not 3/6/12/24.
    assert sleeps == [3.0, 5.0, 8.0], sleeps
