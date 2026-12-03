"""Verification tests for Embedded-AI Harness v3 (all offline, 0 live WQB calls)."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.llm_client import MockLLMClient
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange, TaskResultValidationError
from wqb_harness.pipelines import wave_executor as we_mod
from wqb_harness.pipelines.auto_evolve_payout import EvolvePlanResponse, prepare_evolve_task
from wqb_harness.pipelines.auto_task_runner import build_dry_run_mock_handler
from wqb_harness.pipelines.harness_cli import main as harness_main
from wqb_harness.pipelines.hypothesis_compiler import HypothesisSpecResponse
from wqb_harness.pipelines.jobs import build_handlers
from wqb_harness.pipelines.orchestrator import compute_next_action, solve_and_optionally_ingest
from wqb_harness.pipelines.payout_common import load_wave_batches, make_batch
from wqb_harness.pipelines.planner import Planner
from wqb_harness.pipelines.scheduler import Scheduler
from wqb_harness.pipelines.seed_generator import compile_pending_seeds_to_wave


def _cfg() -> dict[str, Any]:
    cfg = load_settings()
    # Preserve the legacy cold-start contract asserted in this module: the default
    # discovery mode is now PREPARE_SEEDS, so pin the thematic path explicitly.
    cfg.setdefault("harness", {})["default_discovery_mode"] = "hypothesis"
    return cfg


def _mk_storage(tmp_path: Path, name: str = "v3.db") -> StorageManager:
    return StorageManager(db_path=tmp_path / name, config=_cfg())


def _pnl(days: int = 40, seed: int = 1) -> dict[str, float]:
    import math
    start = date(2024, 1, 1)
    cum = 0.0
    out: dict[str, float] = {}
    for d in range(days):
        cum += 0.01 * math.sin((d + 1) * seed * 0.7) + 0.002
        out[(start + timedelta(days=d)).isoformat()] = round(cum, 6)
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


def test_envelope_sha256_integrity_and_tamper_rejection(tmp_path: Path) -> None:
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=_cfg())
    env = ex.create_envelope(
        task_type="hypothesis_spec",
        context={"region": "DEU", "dataset_id": "ds1"},
        instructions=["Test"],
        payload={"fields": [{"id": "f1", "description": "d1"}]},
        response_model=HypothesisSpecResponse,
    )
    assert len(env.envelope_sha256) == 64
    tp = ex.write_task(env, quiet=True)
    loaded = ex.load_envelope(tp)
    assert loaded.envelope_sha256 == env.envelope_sha256

    # Tamper payload and verify load_envelope rejects
    raw = json.loads(tp.read_text(encoding="utf-8"))
    raw["payload"]["fields"].append({"id": "tampered", "description": "bad"})
    tp.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(TaskResultValidationError, match="envelope_sha256 mismatch"):
        ex.load_envelope(tp)


def test_wave_seal_blocks_unsealed_wave_and_unwraps_compile_seeds_dict(tmp_path: Path) -> None:
    st = _mk_storage(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"), ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1")])

    # 1. compile-seeds returns {"batches": [...]} wrapper dict with sealed batches
    with st._connect() as conn:
        for i in range(1, 5):
            conn.execute(
                """
                INSERT INTO seed_signals (region, delay, universe, category, dataset_id, expression, hypothesis, fields_json, status)
                VALUES ('DEU', 1, 'TOP500', 'model', 'ds1', ?, 'hyp', ?, 'PENDING')
                """,
                (f"ts_rank(f{i}, 20)", json.dumps([f"f{i}"])),
            )
    cs_res = compile_pending_seeds_to_wave(
        st, region="DEU", delay=1, universe="TOP500", dataset_id="ds1", sim_mode="QUICK", cfg=_cfg(),
    )
    cs_path = tmp_path / "compile_seeds_wave.json"
    cs_path.write_text(json.dumps(cs_res), encoding="utf-8")
    unwrapped = load_wave_batches([cs_path], require_seal=True)
    assert len(unwrapped) == 1
    assert unwrapped[0]["batch_seal"]

    # 2. Unsealed hand-written wave JSON is blocked by --require-seal
    unsealed_path = tmp_path / "hand_wave.json"
    unsealed_path.write_text(
        json.dumps([
            {
                "dataset_id": "ds1",
                "settings": {"region": "DEU", "universe": "TOP500", "delay": 1, "neutralization": "INDUSTRY", "decay": 6, "truncation": 0.03},
                "expressions": ["rank(f1)", "rank(f2)", "rank(f3)", "rank(f4)"],
            }
        ]),
        encoding="utf-8",
    )
    rc_wave = harness_main(["run-wave", "--dry-run", "--db-path", str(st.db_path), "--wave", str(unsealed_path), "--require-seal"])
    assert rc_wave == 2

    # 3. Un-enveloped spec is blocked by compile-spec --require-envelope
    raw_spec = tmp_path / "raw_spec.json"
    raw_spec.write_text(json.dumps({"region": "DEU", "dataset_id": "ds1", "pillars": {"p1": ["f1"]}}), encoding="utf-8")
    rc_spec = harness_main([
        "compile-spec", "--dry-run", "--db-path", str(st.db_path),
        "--spec", str(raw_spec), "--out", str(tmp_path / "out.json"), "--require-envelope",
    ])
    assert rc_spec == 2


def test_pyramid_kb_context_and_prepare_ingest_hypothesis_station1(tmp_path: Path) -> None:
    st = _mk_storage(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"), ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1")])
    kb = KBStore(config=_cfg())
    pyr = kb.build_pyramid_context(region="DEU", delay=1, category="model", slot_type="PURE_ATOM", query_hint="ds1")
    # The four Pyramid levels, plus the kb/rules handbooks that AGENTS.md points at
    # (they used to be prose only, so an embedded AI never saw them).
    assert set(pyr.keys()) == {
        "level1_slot_and_syntax",
        "level2_vertical_playbooks",
        "level3_regional_and_blockers",
        "level4_community_fts",
        "rulebooks",
    }
    assert isinstance(pyr["rulebooks"], list)
    pc_hits = kb.retrieve_for_symptom(region="DEU", category="model", symptom="PROD_CORRELATION")
    assert any("DT-WQR-013" in p.prescription_id or "DT-WQR-014" in p.prescription_id for p in pc_hits.prescriptions)

    tasks_dir = tmp_path / "tasks"
    wave_out = tmp_path / "hyp_wave.json"
    rc_prep = harness_main([
        "prepare-hypothesis", "--dry-run", "--db-path", str(st.db_path),
        "--tasks-dir", str(tasks_dir), "--region", "DEU", "--delay", "1", "--universe", "TOP500", "--dataset", "ds1",
    ])
    assert rc_prep == 0
    task_files = list(tasks_dir.glob("hyp_task_*.json"))
    assert len(task_files) == 1

    rc_solve = harness_main([
        "solve-task", "--dry-run", "--db-path", str(st.db_path),
        "--tasks-dir", str(tasks_dir), "--task", str(task_files[0]), "--ingest", "--out-wave", str(wave_out),
    ])
    assert rc_solve == 0
    assert wave_out.is_file()
    sealed = load_wave_batches([wave_out], require_seal=True)
    assert len(sealed) >= 1
    with st._connect() as conn:
        explored_cnt = int(conn.execute("SELECT COUNT(*) FROM seed_signals WHERE status = 'EXPLORED'").fetchone()[0])
    assert explored_cnt >= 1


def test_station2_prepare_ingest_evolve_with_prodcorr_feedback_and_delta_distiller_flywheel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    st = _mk_storage(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"), ("f3", "MATRIX", "ds2"), ("f4", "MATRIX", "ds2")])
    s = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=6, truncation=0.03)
    # Seed high-Sharpe mother with PROD_CORRELATION = 0.72 + low-corr Rule B pair
    st.record_sim_result(
        SimResult(
            alpha_id="PC_HIGH_1",
            expression="ts_rank(f1, 20)",
            settings=s,
            sharpe=1.9,
            fitness=1.2,
            turnover=0.2,
            margin_bps=22.0,
            checks=[{"name": "PROD_CORRELATION", "result": "FAIL"}],
            pnl_series=_pnl(40, seed=1),
        ),
        dataset_id="ds1",
        fail_ra_count=1,
        status="SIMULATED",
        tier=1,
        prod_corr=0.72,
    )
    st.record_sim_result(
        SimResult(
            alpha_id="B_PAIR_2",
            expression="ts_rank(f3, 20)",
            settings=s,
            sharpe=0.9,
            fitness=0.6,
            turnover=0.2,
            margin_bps=20.0,
            checks=[{"name": "IS_LADDER_SHARPE", "result": "PASS"}],
            pnl_series=_pnl(40, seed=4),
        ),
        dataset_id="ds2",
        fail_ra_count=0,
        status="PROMISING",
        tier=1,
    )

    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=_cfg())
    kb = KBStore(config=_cfg())
    tp = prepare_evolve_task(st, kb, ex, region="DEU", delay=1, sim_mode="FULL", cfg=_cfg(), dry_run=True)
    assert tp is not None
    env = ex.load_envelope(tp)
    assert env.task_type == "evolve_plan"
    assert env.payload["evolution_benchmarks"]["top_benchmarks"]
    assert env.payload["mothers"][0]["primary_symptom"] == "PROD_CORRELATION"

    llm = MockLLMClient(handler=build_dry_run_mock_handler(ex), config=_cfg())
    wave_out = tmp_path / "evolve_wave.json"
    solve_res = solve_and_optionally_ingest(
        tp, cfg=_cfg(), storage=st, adapter=None, kb=kb, exchange=ex, llm=llm, ingest=True, out_wave_path=wave_out, dry_run=True,
    )
    assert solve_res["ingested"] is True
    batches = load_wave_batches([wave_out], require_seal=True)
    assert any(b.get("optimization_meta_per_item") for b in batches)

    class _BreakthroughAdapter:
        def submit_multi_simulation(self, exprs: list[str], settings: SimSettings, **_: Any) -> list[SimResult]:
            return [
                SimResult(
                    alpha_id=f"CHILD_{i}",
                    expression=expr,
                    settings=settings,
                    sharpe=2.4,
                    fitness=1.6,
                    turnover=0.18,
                    margin_bps=28.0,
                    checks=[{"name": "IS_LADDER_SHARPE", "result": "PASS"}],
                    pnl_series=_pnl(40, seed=10 + i),
                )
                for i, expr in enumerate(exprs)
            ]

    monkeypatch.setattr(we_mod, "make_storage_and_adapter", lambda cfg, dry_run, db_path=None: (st, _BreakthroughAdapter()))
    run_res = we_mod.run_wave_batches(batches, dry_run=False, db_path=st.db_path, config=_cfg(), global_slots=0)
    assert run_res["zero_fail"] >= 4
    breakthroughs = st.fetch_undistilled_breakthroughs(region="DEU")
    assert len(breakthroughs) >= 1


def test_orchestrator_next_action_waiting_for_ai_and_priority_transitions(tmp_path: Path) -> None:
    st = _mk_storage(tmp_path)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=_cfg())

    # 1. No cached fields -> SYNC_FIELDS
    act1 = compute_next_action(st, ex, region="DEU", delay=1, universe="TOP500", dataset_id="ds1", cfg=_cfg())
    assert act1["stage"] == "SYNC_FIELDS"

    # 2. Seed fields -> PREPARE_HYPOTHESIS
    _seed_fields(st, [("f1", "MATRIX", "ds1")])
    act2 = compute_next_action(st, ex, region="DEU", delay=1, universe="TOP500", dataset_id="ds1", cfg=_cfg())
    assert act2["stage"] == "PREPARE_HYPOTHESIS"

    # 3. Pending envelope in workspace/tasks -> WAITING_FOR_AI
    env = ex.create_envelope(
        task_type="hypothesis_spec",
        context={"region": "DEU", "dataset_id": "ds1"},
        instructions=["Test"],
        payload={"fields": [{"id": "f1", "description": "d1"}]},
        response_model=HypothesisSpecResponse,
    )
    ex.write_task(env, quiet=True)
    act3 = compute_next_action(st, ex, region="DEU", delay=1, universe="TOP500", dataset_id="ds1", cfg=_cfg())
    assert act3["stage"] == "WAITING_FOR_AI"
    assert act3["blocked_by_pending_tasks"] is True


def test_jobs_symptom_optimize_fixed_and_planner_enqueues_distill(tmp_path: Path) -> None:
    st = _mk_storage(tmp_path)
    cfg = {**_cfg(), "harness": {**_cfg().get("harness", {}), "tasks_dir": str(tmp_path / "tasks")}}
    _seed_fields(st, [("f1", "MATRIX", "model109"), ("f2", "MATRIX", "model109")])
    s = SimSettings(region="DEU", universe="TOP500", delay=1, neutralization="INDUSTRY", decay=6, truncation=0.03)
    st.record_sim_result(
        SimResult(
            alpha_id="OPT_P1",
            expression="ts_rank(f1, 20)",
            settings=s,
            sharpe=1.6,
            fitness=0.9,
            turnover=0.25,
            margin_bps=12.0,
            checks=[{"name": "LOW_SUB_UNIVERSE_SHARPE", "result": "FAIL"}],
            pnl_series=_pnl(40, seed=2),
        ),
        dataset_id="model109",
        fail_ra_count=1,
        status="SIMULATED",
        tier=1,
    )

    # 1. llm=None -> returns WAITING_FOR_AI without FileExchange ImportError
    handlers_wait = build_handlers(
        adapter_factory=lambda: None,
        llm_factory=lambda: None,
        cfg=cfg,
        storage=st,
        dry_run=True,
    )
    res_wait = handlers_wait["symptom_optimize"]({"region": "DEU", "dataset": "model109", "alpha_id": "OPT_P1"})
    assert res_wait["status"] == "WAITING_FOR_AI"
    assert Path(res_wait["task_path"]).is_file()

    # 2. Planner.tick() enqueues distill when undistilled breakthrough exists
    st.record_optimization_run(
        task_id="t1",
        region="DEU",
        category="model109",
        dataset_id="model109",
        parent_alpha_id="OPT_P1",
        symptom_code="LOW_SUB_UNIVERSE_SHARPE",
        slot_index=1,
        slot_type="convergent",
        prescription_id="DT-WQR-008",
        tactic_signature="wqr_group_backfill_group_rank",
        child_expression="quantile(ts_rank(f1, 20), driver='gaussian')",
        child_alpha_id="OPT_C1",
        parent_sharpe=1.6,
        child_sharpe=2.1,
        parent_margin_bps=12.0,
        child_margin_bps=22.0,
        parent_fail_ra_count=1,
        child_fail_ra_count=0,
        parent_self_corr=0.2,
        child_self_corr=0.2,
        delta_gate_passed=True,
        distilled=False,
    )
    sched = Scheduler(st, cfg, adapter_factory=lambda: None, llm_factory=lambda: None, stop_file=tmp_path / "STOP")
    Planner(sched, cfg).tick()
    with st._connect() as conn:
        job_types = {r[0] for r in conn.execute("SELECT job_type FROM job_queue").fetchall()}
    assert "distill" in job_types
