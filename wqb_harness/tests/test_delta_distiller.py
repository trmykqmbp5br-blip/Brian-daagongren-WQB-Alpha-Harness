"""Unit tests for Task 5: Delta Gate, 3-Fail Blocker Auto-Promotion, and Closed-Loop Distillation."""
from __future__ import annotations

import json
from pathlib import Path

from wqb_harness.core.config import load_settings
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange
from wqb_harness.pipelines.delta_distiller import (
    DeltaDistillerPipeline,
    evaluate_delta_gate,
)


def test_delta_gate_accepts_ra_cleared_and_significant_leap_and_rejects_noise() -> None:
    cfg = load_settings()

    # Condition A: RA cleared (1 -> 0) with Sharpe preserved (>= parent - 0.05) -> PASS
    ok_a, reason_a = evaluate_delta_gate(
        {
            "parent_sharpe": 1.40,
            "child_sharpe": 1.37,
            "parent_margin_bps": 12.0,
            "child_margin_bps": 12.1,
            "parent_fail_ra_count": 1,
            "child_fail_ra_count": 0,
            "parent_self_corr": 0.20,
            "child_self_corr": 0.25,
        },
        cfg,
    )
    assert ok_a is True
    assert "RA cleared" in reason_a

    # Condition B: Significant leap (+0.30 Sharpe & +3.0 bps Margin) -> PASS
    ok_b, reason_b = evaluate_delta_gate(
        {
            "parent_sharpe": 1.00,
            "child_sharpe": 1.30,
            "parent_margin_bps": 10.0,
            "child_margin_bps": 13.0,
            "parent_fail_ra_count": 0,
            "child_fail_ra_count": 0,
            "parent_self_corr": 0.20,
            "child_self_corr": 0.28,
        },
        cfg,
    )
    assert ok_b is True
    assert "Condition B" in reason_b

    # Weak noise (+0.03 Sharpe, no RA clear) -> BLOCKED
    ok_noise, _ = evaluate_delta_gate(
        {
            "parent_sharpe": 1.10,
            "child_sharpe": 1.13,
            "parent_margin_bps": 11.0,
            "child_margin_bps": 11.2,
            "parent_fail_ra_count": 1,
            "child_fail_ra_count": 1,
            "parent_self_corr": 0.20,
            "child_self_corr": 0.21,
        },
        cfg,
    )
    assert ok_noise is False

    # Excessive SelfCorr degradation (+0.15 > 0.10) -> BLOCKED even if Sharpe jumped
    ok_sc_bad, reason_sc = evaluate_delta_gate(
        {
            "parent_sharpe": 1.00,
            "child_sharpe": 1.50,
            "parent_margin_bps": 10.0,
            "child_margin_bps": 15.0,
            "parent_fail_ra_count": 1,
            "child_fail_ra_count": 0,
            "parent_self_corr": 0.20,
            "child_self_corr": 0.35,
        },
        cfg,
    )
    assert ok_sc_bad is False
    assert "SelfCorr degraded" in reason_sc


def test_three_consecutive_failures_auto_promote_to_blocker_markdown(tmp_path: Path) -> None:
    cfg = load_settings()
    cfg["delta_distiller"]["blocker_fail_streak"] = 3
    cfg["delta_distiller"]["blocker_min_distinct_parents"] = 1
    storage = StorageManager(db_path=tmp_path / "state.db", config=cfg)
    kb = KBStore(kb_dir=tmp_path / "kb", config=cfg)
    exchange = TaskExchange(tasks_dir=tmp_path / "tasks")
    distiller = DeltaDistillerPipeline(storage, kb, exchange, config=cfg)

    base_fail_run = {
        "region": "USA",
        "category": "fundamental",
        "dataset_id": "fundamental6",
        "parent_alpha_id": "P1",
        "child_alpha_id": "C1",
        "symptom_code": "LOW_MARGIN",
        "tactic_signature": "ts_delta_5",
        "parent_sharpe": 1.10,
        "child_sharpe": 1.11,  # delta = +0.01 < 0.05 -> fail streak +1
        "parent_margin_bps": 8.0,
        "child_margin_bps": 7.5,
        "parent_fail_ra_count": 1,
        "child_fail_ra_count": 1,
        "parent_self_corr": 0.2,
        "child_self_corr": 0.2,
    }

    # Fails 1 and 2: not yet promoted
    _, _, p1 = distiller.evaluate_and_track_streak(base_fail_run)
    _, _, p2 = distiller.evaluate_and_track_streak(base_fail_run)
    assert p1 is None and p2 is None
    assert kb.load_blockers("USA", symptom="LOW_MARGIN") == []

    # Fail 3: auto-promoted atomically to kb/blockers/USA_blockers.md
    _, _, p3 = distiller.evaluate_and_track_streak(base_fail_run)
    assert p3 == "ts_delta_5"
    blocker_file = tmp_path / "kb" / "blockers" / "USA_blockers.md"
    assert blocker_file.is_file()
    loaded = kb.load_blockers("USA", symptom="LOW_MARGIN", category="fundamental")
    assert len(loaded) == 1
    assert loaded[0].tactic_signature == "ts_delta_5"
    assert loaded[0].fail_streak == 3


def test_distill_writes_layer1_playbook_and_immediately_retrievable_next_round(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "state.db")
    kb = KBStore(kb_dir=tmp_path / "kb")
    exchange = TaskExchange(tasks_dir=tmp_path / "tasks")
    distiller = DeltaDistillerPipeline(storage, kb, exchange)

    # Insert one Delta-Gate-passed run into optimization_runs
    run_id = storage.record_optimization_run(
        task_id="opt_test_001",
        region="USA",
        category="fundamental",
        dataset_id="fundamental6",
        parent_alpha_id="PAR01",
        symptom_code="LOW_2Y_SHARPE",
        slot_index=1,
        slot_type="convergent",
        prescription_id="P-GLOBAL-004",
        tactic_signature="ts_zscore_126+winsorize_std3",
        child_expression="winsorize(ts_zscore(fund_ebitda / fund_assets, 126), std=3)",
        child_alpha_id="CHD01",
        parent_sharpe=1.00,
        child_sharpe=1.45,
        parent_margin_bps=11.0,
        child_margin_bps=15.0,
        parent_fail_ra_count=1,
        child_fail_ra_count=0,
        parent_self_corr=0.22,
        child_self_corr=0.25,
        delta_gate_passed=True,
        distilled=False,
    )

    task_path = distiller.prepare_distill(region="USA", dataset_id="fundamental6", dry_run=True)
    assert task_path is not None
    env = exchange.load_envelope(task_path)
    res_path = Path(env.expected_result_path)
    res_path.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "run_id": run_id,
                        "title": "半年窗口时序ZScore修复近2年衰退",
                        "symptom": "LOW_2Y_SHARPE",
                        "tactic_signature": "ts_zscore_126+winsorize_std3",
                        "operator_pattern": "winsorize(ts_zscore({x}, 126), std=3)",
                        "evidence": "USA fundamental6 PAR01->CHD01 Sharpe +0.45, Margin +4.0bps, RA 1->0",
                        "boundary": "适用于季度更新频率的基本面比率",
                        "target_scope": "region_category",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    summary = distiller.ingest_distill(result_path=res_path)
    assert summary.distilled_count == 1
    assert summary.marked_run_ids == [run_id]
    assert (tmp_path / "kb" / "playbooks" / "USA_fundamental.md").is_file()

    # Verify closed-loop self-proof: next retrieve_for_symptom IMMEDIATELY hits the distilled prescription!
    kb_res = kb.retrieve_for_symptom("USA", "fundamental", "LOW_2Y_SHARPE")
    assert kb_res.layer1_hits >= 1
    assert kb_res.prescriptions[0].tactic_signature == "ts_zscore_126+winsorize_std3"
    assert storage.fetch_undistilled_breakthroughs(region="USA") == []
