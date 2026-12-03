"""Unit tests for Task 4: Symptom Diagnoser & 3+1 Constrained SymptomOptimizerPipeline."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from wqb_harness.core.config import get_region_config, load_settings
from wqb_harness.core.kb_store import BlockerRule, KBStore, PlaybookEntry
from wqb_harness.core.models import SimResult, SimSettings
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange, TaskResultValidationError
from wqb_harness.pipelines.enhancer import SimBudgetTracker
from wqb_harness.pipelines.run_phase2 import DryRunWQBAdapter
from wqb_harness.pipelines.symptom_optimizer import (
    SymptomOptimizerPipeline,
    diagnose_alpha_symptoms,
)


def test_diagnose_alpha_symptoms_detects_subuniverse_and_low_margin() -> None:
    cfg = load_settings()
    usa_cfg = get_region_config(cfg, "USA")

    row = {
        "sharpe": 1.35,
        "margin": 6.5,  # < 10.0 bps -> LOW_MARGIN
        "checks_json": json.dumps(
            [
                {"name": "LOW_SUB_UNIVERSE_SHARPE", "result": "WARNING"},
                {"name": "MATCHES_THEMES", "result": "WARNING"},
            ]
        ),
    }
    syms = diagnose_alpha_symptoms(row, usa_cfg, cfg)
    assert syms == ["LOW_SUB_UNIVERSE_SHARPE", "LOW_MARGIN"]

    # min_parent_sharpe is now 1.20 (single authoritative value with prepare_evolve);
    # keep the weak-but-promising band [1.20, 1.25) inside the diagnostic window.
    row_weak = {"sharpe": 1.22, "margin": 14.0, "checks_json": "[]"}
    assert diagnose_alpha_symptoms(row_weak, usa_cfg, cfg) == ["WEAK_SHARPE_WITH_POTENTIAL"]


def _setup_optimizer_env(tmp_path: Path) -> tuple[SymptomOptimizerPipeline, StorageManager, KBStore, TaskExchange, Path]:
    cfg = load_settings()
    storage = StorageManager(db_path=tmp_path / "state.db", config=cfg)
    kb = KBStore(kb_dir=tmp_path / "kb", config=cfg)
    exchange = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)
    adapter = DryRunWQBAdapter(data_dir=tmp_path, config=cfg)

    # Seed Layer 1 prescription & blocker
    kb.append_playbook_entry(
        PlaybookEntry(
            prescription_id="P-USA-001",
            symptom="LOW_SUB_UNIVERSE_SHARPE",
            title="Winsorize + Industry Rank",
            region="USA",
            category="fundamental",
            tactic_signature="winsorize_std3+group_industry",
            operator_pattern="group_rank(winsorize({x}, std=3), industry)",
            evidence="Stabilizes subuniverse",
            boundary="Avoid double neutralization",
        )
    )
    kb.upsert_blocker_rule(
        BlockerRule(
            region="USA",
            category="fundamental",
            dataset_id="fundamental6",
            symptom="LOW_SUB_UNIVERSE_SHARPE",
            tactic_signature="banned_tactic_delta",
            fail_streak=3,
            reason="Repeatedly failed in USA fundamental",
        )
    )

    # Seed parent alpha with LOW_SUB_UNIVERSE_SHARPE failure
    settings = SimSettings(region="USA", universe="TOP3000", delay=1, neutralization="SUBINDUSTRY")
    storage.record_sim_result(
        SimResult(
            alpha_id="PAR00001",
            expression="fund_ebitda / fund_assets",
            settings=settings,
            sharpe=1.05,
            fitness=0.75,
            turnover=0.14,
            margin_bps=12.0,
            long_count=200,
            short_count=200,
            checks=[{"name": "LOW_SUB_UNIVERSE_SHARPE", "result": "FAIL"}],
        ),
        dataset_id="fundamental6",
        fail_ra_count=1,
        tier=0,
    )

    pipeline = SymptomOptimizerPipeline(adapter, storage, kb, exchange, config=cfg)
    task_path = pipeline.prepare_optimize(
        region="USA", dataset_id="fundamental6", category="fundamental", alpha_id="PAR00001", dry_run=True
    )
    assert task_path is not None
    return pipeline, storage, kb, exchange, task_path


def _valid_opt_payload(pid: str = "P-USA-001", tactic: str = "winsorize_std3+group_industry", suffix: str = "") -> dict[str, Any]:
    return {
        "shared_settings_override": {},
        "slots": [
            {
                "slot_index": 1,
                "slot_type": "convergent",
                "prescription_id": pid,
                "tactic_signature": tactic,
                "expression": f"group_rank(winsorize(fund_ebitda / fund_assets, std=3), industry){suffix}",
                "rationale": "Apply prescription",
            },
            {
                "slot_index": 2,
                "slot_type": "exploration",
                "prescription_id": None,
                "tactic_signature": "winsorize_std4+rank",
                "expression": f"rank(winsorize(fund_ebitda / fund_assets, std=4)){suffix}",
                "rationale": "Exploratory mild winsorize (adaptive 1+3 fallback)",
            },
            {
                "slot_index": 3,
                "slot_type": "exploration",
                "prescription_id": None,
                "tactic_signature": "ts_decay_5+winsorize",
                "expression": f"ts_decay_linear(winsorize(fund_ebitda / fund_assets, std=3), 5){suffix}",
                "rationale": "Exploratory smooth + winsorize",
            },
            {
                "slot_index": 4,
                "slot_type": "exploration",
                "prescription_id": None,
                "tactic_signature": "explore_cash_confirm",
                "expression": f"rank(fund_ebitda / fund_assets) + rank(fund_cash / fund_assets){suffix}",
                "rationale": "Companion cash confirmation",
            },
        ],
    }


def test_ingest_optimize_rejects_bad_structure_fake_pid_and_blocker_hit(tmp_path: Path) -> None:
    pipeline, _storage, _kb, exchange, task_path = _setup_optimizer_env(tmp_path)
    env = exchange.load_envelope(task_path)
    res_path = Path(env.expected_result_path)
    budget = SimBudgetTracker(8)

    # 1. Non 3+1 structure (slot 4 marked convergent) -> rejected with 0 quota spent
    bad_struct = _valid_opt_payload()
    bad_struct["slots"][3]["slot_type"] = "convergent"
    bad_struct["slots"][3]["prescription_id"] = "P-USA-001"
    res_path.write_text(json.dumps(bad_struct), encoding="utf-8")
    with pytest.raises(TaskResultValidationError):
        pipeline.ingest_optimize(result_path=res_path, budget=budget, dry_run=True)
    assert budget.spent == 0

    # 2. Fabricated prescription_id not in task menu -> rejected with 0 quota spent
    bad_pid = _valid_opt_payload(pid="P-FAKE-999")
    res_path.write_text(json.dumps(bad_pid), encoding="utf-8")
    with pytest.raises(TaskResultValidationError) as exc_pid:
        pipeline.ingest_optimize(result_path=res_path, budget=budget, dry_run=True)
    assert "P-FAKE-999" in str(exc_pid.value)
    assert budget.spent == 0

    # 3. Blocker tactic_signature hit -> rejected with 0 quota spent
    bad_blocker = _valid_opt_payload(tactic="banned_tactic_delta")
    res_path.write_text(json.dumps(bad_blocker), encoding="utf-8")
    with pytest.raises(TaskResultValidationError) as exc_blk:
        pipeline.ingest_optimize(result_path=res_path, budget=budget, dry_run=True)
    assert "blacklisted" in str(exc_blk.value).lower()
    assert budget.spent == 0


def test_parent_alpha_capped_at_max_rounds_per_parent_2(tmp_path: Path) -> None:
    pipeline, storage, _kb, exchange, task_path1 = _setup_optimizer_env(tmp_path)
    budget = SimBudgetTracker(12)

    # Round 1
    env1 = exchange.load_envelope(task_path1)
    res1 = Path(env1.expected_result_path)
    res1.write_text(json.dumps(_valid_opt_payload()), encoding="utf-8")
    sum1 = pipeline.ingest_optimize(result_path=res1, budget=budget, dry_run=True)
    assert sum1.sims_spent == 4
    assert storage.count_optimization_rounds("PAR00001") == 1

    # Round 2 (with distinct expressions so MD5 differs)
    task_path2 = pipeline.prepare_optimize(
        region="USA", dataset_id="fundamental6", category="fundamental", alpha_id="PAR00001", dry_run=True
    )
    assert task_path2 is not None
    env2 = exchange.load_envelope(task_path2)
    res2 = Path(env2.expected_result_path)
    res2.write_text(json.dumps(_valid_opt_payload(suffix=" * 1.01")), encoding="utf-8")
    sum2 = pipeline.ingest_optimize(result_path=res2, budget=budget, dry_run=True)
    assert sum2.sims_spent == 4
    assert storage.count_optimization_rounds("PAR00001") == 2

    # Round 3 MUST be blocked (max_rounds_per_parent=2)
    with pytest.raises(ValueError) as exc_max:
        pipeline.prepare_optimize(
            region="USA", dataset_id="fundamental6", category="fundamental", alpha_id="PAR00001", dry_run=True
        )
    assert "max_rounds_per_parent=2" in str(exc_max.value)
