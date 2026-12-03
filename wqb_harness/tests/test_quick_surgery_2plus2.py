"""Targeted regressions for config-driven 2+2 slots + early QUICK surgery.

Covers the 5 acceptance items in ai权限问题.md:
2+2 envelope validation, adaptive 1+3/0+4 fallback, QUICK mother selection,
QUICK surgery round cap, and hard-structural-fault filtering.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from wqb_harness.core.config import load_settings
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange, TaskResultValidationError
from wqb_harness.pipelines import auto_evolve_payout as ae
from wqb_harness.pipelines import symptom_optimizer as so
from wqb_harness.pipelines.orchestrator import compute_next_action

CFG = load_settings()


# ---------------------------------------------------------------------------
# 1. resolve_slot_split honours config and defaults to 2+2.
# ---------------------------------------------------------------------------
def test_resolve_slot_split_default_2_plus_2() -> None:
    cfg = copy.deepcopy(CFG)
    cfg["symptom_optimizer"]["adaptive_slot_fallback"] = False
    assert so.resolve_slot_split(cfg, total_slots=4, available_prescriptions=10) == (2, 2)
    assert so.resolve_slot_split(cfg, total_slots=8, available_prescriptions=10) == (4, 4)


# ---------------------------------------------------------------------------
# 2. Adaptive fallback: 1 prescription -> 1+3, 0 -> 0+4.
# ---------------------------------------------------------------------------
def test_resolve_slot_split_adaptive_fallback() -> None:
    cfg = copy.deepcopy(CFG)
    cfg["symptom_optimizer"]["adaptive_slot_fallback"] = True
    assert so.resolve_slot_split(cfg, total_slots=4, available_prescriptions=1) == (1, 3)
    assert so.resolve_slot_split(cfg, total_slots=4, available_prescriptions=0) == (0, 4)


def test_zero_convergent_all_exploration_response_valid() -> None:
    """0+4 pure-exploration responses must pass the relaxed Pydantic schema."""
    payload = {
        "slots": [
            {"slot_index": i, "slot_type": "exploration", "prescription_id": None,
             "tactic_signature": f"explore_{i}", "expression": f"rank(f{i})",
             "rationale": "Free exploration"}
            for i in range(1, 5)
        ]
    }
    parsed = so.OptimizationBatchResponse.model_validate(payload)
    assert [s.slot_type for s in parsed.slots] == ["exploration"] * 4


# ---------------------------------------------------------------------------
# 3-5. QUICK mothers selected by prepare_evolve_task; hard faults filtered;
#      round cap stops re-selection; orchestrator emits SYMPTOM_EVOLVE.
# ---------------------------------------------------------------------------
def _seed_state(tmp_path: Path, *, aid: str, sharpe: float, checks: list[dict],
                status: str = "QUICK_SIMULATED", fld: str = "f1") -> tuple[StorageManager, dict]:
    cfg = copy.deepcopy(CFG)
    db = tmp_path / "q.db"
    st = StorageManager(db_path=db, config=cfg)
    with st._connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO datafields_cache "
            "(region,delay,universe,instrument_type,dataset_id,field_id,field_type,description,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','ds1',?,'MATRIX','f',datetime('now'))",
            (fld,),
        )
        conn.execute(
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
            "region, universe, delay, neutralization, decay, truncation, status, sharpe, fitness, "
            "long_count, short_count, checks_json) "
            "VALUES (?,?,?,?,'DEU','TOP500',1,'INDUSTRY',6,0.03,?,?,?,60,60,?)",
            (aid + "_md5", aid, f"rank({fld})", f"rank({fld})", status, sharpe, sharpe * 0.8,
             json.dumps(checks)),
        )
    return st, cfg


def test_quick_mother_selected_and_orchestrator_triggers(tmp_path: Path, monkeypatch) -> None:
    checks = [{"name": "HIGH_TURNOVER", "result": "FAIL"}]
    st, cfg = _seed_state(tmp_path, aid="QSEED", sharpe=1.05, checks=checks)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)

    with st._connect() as conn:
        conn.execute(
            "INSERT INTO dataset_snapshots (region,delay,universe,instrument_type,dataset_id,is_complete,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','ds1',1,datetime('now'))"
        )
    action = compute_next_action(st, ex, region="DEU", delay=1,
                                 dataset_id="ds1", cfg=cfg)
    assert action["stage"] == "SYMPTOM_EVOLVE"
    assert action["quick_stuck_count"] >= 1
    assert action["full_stuck_count"] == 0

    # prepare_evolve_task selects the QUICK seed as a mother.
    from wqb_harness.core.kb_store import KBStore

    kb = KBStore(config=cfg)
    env_path = ae.prepare_evolve_task(
        st, kb, ex, region="DEU", delay=1, max_parents=4, cfg=cfg,
    )
    assert env_path is not None
    env = ex.load_envelope(Path(env_path))
    quick_mothers = [m for m in env.payload.get("mothers", [])
                     if m.get("parent_source") == "QUICK"]
    assert any(m["alpha_id"] == "QSEED" for m in quick_mothers)


def test_quick_surgery_round_cap_stops_reselection(tmp_path: Path) -> None:
    checks = [{"name": "HIGH_TURNOVER", "result": "FAIL"}]
    st, cfg = _seed_state(tmp_path, aid="QCAP", sharpe=1.05, checks=checks)
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO optimization_runs (task_id, region, category, dataset_id, parent_alpha_id, "
            "symptom_code, slot_index, slot_type, tactic_signature, child_expression, child_alpha_id, "
            "delta_gate_passed, distilled) "
            "VALUES('t','DEU','ds1','ds1','QCAP','HIGH_TURNOVER',1,'quick_surgery',"
            "'quick_light_surgery','','',0,0)"
        )
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO dataset_snapshots (region,delay,universe,instrument_type,dataset_id,is_complete,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','ds1',1,datetime('now'))"
        )
    action = compute_next_action(st, ex, region="DEU", delay=1,
                                 dataset_id="ds1", cfg=cfg)
    assert action.get("quick_stuck_count", 0) == 0


def test_hard_structural_fault_quick_seed_filtered(tmp_path: Path) -> None:
    checks = [{"name": "CONCENTRATED_WEIGHT", "result": "FAIL"}]
    st, cfg = _seed_state(tmp_path, aid="QHARD", sharpe=1.05, checks=checks)
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)

    with st._connect() as conn:
        conn.execute(
            "INSERT INTO dataset_snapshots (region,delay,universe,instrument_type,dataset_id,is_complete,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','ds1',1,datetime('now'))"
        )
    action = compute_next_action(st, ex, region="DEU", delay=1,
                                 dataset_id="ds1", cfg=cfg)
    assert action.get("quick_stuck_count", 0) == 0

    from wqb_harness.core.kb_store import KBStore

    env_path = ae.prepare_evolve_task(
        st, KBStore(config=cfg), ex, region="DEU", delay=1,
        max_parents=4, cfg=cfg,
    )
    if env_path is not None:
        env = ex.load_envelope(Path(env_path))
        assert not any(m["alpha_id"] == "QHARD"
                       for m in env.payload.get("mothers", []))


# ---------------------------------------------------------------------------
# 6-7. Orchestrator / prepare_evolve口径一致: low-coverage and DISTINCT task_id.
# ---------------------------------------------------------------------------
def test_low_coverage_quick_seed_not_counted(tmp_path: Path) -> None:
    """long_count+short_count<50 must not produce a SYMPTOM_EVOLVE spin."""
    cfg = copy.deepcopy(CFG)
    db = tmp_path / "low.db"
    st = StorageManager(db_path=db, config=cfg)
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO dataset_snapshots (region,delay,universe,instrument_type,dataset_id,is_complete,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','ds1',1,datetime('now'))"
        )
        conn.execute(
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
            "region, universe, delay, neutralization, decay, truncation, status, sharpe, fitness, "
            "long_count, short_count, checks_json) "
            "VALUES ('low_md5','QLOW','rank(f1)','rank(f1)','DEU','TOP500',1,'INDUSTRY',6,0.03,"
            "'QUICK_SIMULATED',1.05,0.84,10,10,?)",
            (json.dumps([{"name": "HIGH_TURNOVER", "result": "FAIL"}]),),
        )
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)
    action = compute_next_action(st, ex, region="DEU", delay=1,
                                 dataset_id="ds1", cfg=cfg)
    assert action.get("quick_stuck_count", 0) == 0
    assert action["stage"] != "SYMPTOM_EVOLVE"


def test_round_count_uses_distinct_task_ids(tmp_path: Path) -> None:
    """4 slot rows from ONE task count as 1 round, not 4 (max_rounds=1 still full)."""
    cfg = copy.deepcopy(CFG)
    db = tmp_path / "rounds.db"
    st = StorageManager(db_path=db, config=cfg)
    with st._connect() as conn:
        conn.execute(
            "INSERT INTO dataset_snapshots (region,delay,universe,instrument_type,dataset_id,is_complete,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','ds1',1,datetime('now'))"
        )
        conn.execute(
            "INSERT INTO alphas_record (md5_hash, alpha_id, expression, canonical_expression, "
            "region, universe, delay, neutralization, decay, truncation, status, sharpe, fitness, "
            "long_count, short_count, checks_json) "
            "VALUES ('r_md5','QRND','rank(f1)','rank(f1)','DEU','TOP500',1,'INDUSTRY',6,0.03,"
            "'QUICK_SIMULATED',1.05,0.84,60,60,?)",
            (json.dumps([{"name": "HIGH_TURNOVER", "result": "FAIL"}]),),
        )
        for slot in range(4):
            conn.execute(
                "INSERT INTO optimization_runs (task_id, region, category, dataset_id, parent_alpha_id, "
                "symptom_code, slot_index, slot_type, tactic_signature, child_expression, child_alpha_id, "
                "delta_gate_passed, distilled) "
                "VALUES ('one_task','DEU','ds1','ds1','QRND','HIGH_TURNOVER',?,'quick_surgery',"
                "'quick_light_surgery','','',0,0)",
                (slot + 1,),
            )
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)
    assert st.count_optimization_rounds("QRND") == 1
    action = compute_next_action(st, ex, region="DEU", delay=1,
                                 dataset_id="ds1", cfg=cfg)
    assert action.get("quick_stuck_count", 0) == 0
