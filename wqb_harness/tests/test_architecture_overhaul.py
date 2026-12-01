"""Tests for the ZX39697 + GM/AEGIS/AlphaForge architecture overhaul."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from wqb_harness.core.config import load_settings
from wqb_harness.core.gates import compute_value_factor_diversity, evaluate_evidence_completeness
from wqb_harness.core.llm_client import MockLLMClient
from wqb_harness.core.local_corr import (
    compute_portfolio_mean_pairwise_corr,
    evaluate_portfolio_candidate_impact,
)
from wqb_harness.core.op_compressor import compress_expression, measure_expression_complexity
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange
from wqb_harness.pipelines import auto_evolve_payout as evolve_mod
from wqb_harness.pipelines import hypothesis_compiler as hc
from wqb_harness.pipelines import payout_ranker as pr
from wqb_harness.pipelines.auto_task_runner import AutoTaskRunner
from wqb_harness.pipelines.enhancer import SimBudgetTracker
from wqb_harness.pipelines.field_prober import FieldProberPipeline, build_field_probe_extended_batch
from wqb_harness.pipelines.harness_cli import main as harness_main
from wqb_harness.pipelines.jobs import build_handlers
from wqb_harness.pipelines.library_selector import format_library_ranking_md, score_datasets
from wqb_harness.pipelines.run_phase2 import DryRunWQBAdapter
from wqb_harness.pipelines.settings_sweep import (
    build_stepwise_sweep_wave,
    select_stage1_representatives,
)
from wqb_harness.tests.test_payout_workflow import CFG, _mkdb, _pnl, _seed_alpha, _seed_fields


# ---------------------------------------------------------------------------
# 1. ZX39697 OP Lossless Compressor & PPA Route Meter
# ---------------------------------------------------------------------------

def test_op_compressor_strips_monotonic_and_folds_arithmetic() -> None:
    res = compress_expression("rank(zscore(add(f1, reverse(f2))))", delay=1)
    assert res.changed
    assert res.compressed == "rank(subtract(f1, f2))"
    assert res.after.genius_distinct_ops < res.before.genius_distinct_ops


def test_op_compressor_if_else_not_and_max_min_clamp() -> None:
    res1 = compress_expression("if_else(not(greater(f1, 0)), f2, f3)")
    assert res1.compressed == "if_else(greater(f1, 0), f3, f2)"

    res2 = compress_expression("max(min(f1, 10), -10)")
    assert res2.compressed == "clamp(f1, -10, 10)"
    assert res2.after.ppa_calls < res2.before.ppa_calls


def test_op_compressor_preserves_ppa_8_cap_on_add_to_double_subtract() -> None:
    # Already 8 PPA calls with add + subtract: MUST NOT turn add into subtract(a, subtract(0, b)) (would become 9!)
    expr = "winsorize(add(subtract(ts_mean(f1, 5), ts_mean(f2, 5)), rank(ts_std_dev(ts_delta(f3, 1), 10))), std=3)"
    m_before = measure_expression_complexity(expr, delay=1)
    assert m_before.ppa_calls == 8
    res = compress_expression(expr, delay=1, preserve_ppa_cap=True)
    assert res.after.ppa_calls <= 8
    assert res.after.ppa_eligible is True


def test_ppa_forced_route_detection_lesson_61() -> None:
    m_ppa = measure_expression_complexity("rank(ts_delta(f1, 5))", delay=1)
    assert m_ppa.ppa_forced_route is True
    assert m_ppa.ppa_eligible is True

    m_ra = measure_expression_complexity(
        "quantile(add(rank(ts_delta(f1, 5)), multiply(rank(f2), subtract(1, rank(f3)))), driver='gaussian')"
        " + rank(ts_mean(f4, 22))",
        delay=1,
    )
    assert m_ra.field_count == 4
    assert m_ra.ppa_forced_route is False


# ---------------------------------------------------------------------------
# 2. Portfolio Mean Pairwise Corr (rho_bar) & Value Factor Diversity
# ---------------------------------------------------------------------------

def test_mean_pairwise_corr_and_candidate_impact() -> None:
    p1 = _pnl(n=100, seed=1)
    p2 = _pnl(n=100, seed=2)
    p3_copy = dict(p1)  # identical to p1 -> pushes rho_bar up!
    p4_ortho = _pnl(n=100, seed=99)

    base_pnls = {"A1": p1, "A2": p2}
    imp_bad = evaluate_portfolio_candidate_impact(p3_copy, base_pnls, candidate_id="DUP")
    imp_good = evaluate_portfolio_candidate_impact(p4_ortho, base_pnls, candidate_id="ORTHO")
    assert imp_bad["mean_corr_after"] > imp_good["mean_corr_after"]
    assert imp_bad["max_corr"] > 0.95


def test_value_factor_diversity_and_evidence_completeness() -> None:
    div = compute_value_factor_diversity(
        [
            {"region": "DEU", "delay": 1, "dataset_id": "ds1", "is_atom": True},
            {"region": "DEU", "delay": 1, "dataset_id": "ds2", "is_atom": True},
            {"region": "USA", "delay": 1, "dataset_id": "ds3", "is_atom": False},
        ],
        total_pyramid_categories=6,
    )
    assert div["N"] == 3 and div["A"] == 2 and div["P"] == 3
    assert div["S_A"] == pytest.approx(2 / 3, abs=1e-3)
    assert div["S_P"] == pytest.approx(0.5, abs=1e-3)
    assert div["diversity_score"] > 0

    inc = evaluate_evidence_completeness(checks=[], yearly_stats=None, self_corr=None, prod_corr=0.4)
    assert inc["complete"] is False
    assert inc["status"] == "NEEDS_EVIDENCE"

    comp = evaluate_evidence_completeness(
        checks=[{"name": "INVESTABILITY_CONSTRAINED", "result": "PASS", "value": 1.45}],
        yearly_stats=[{"year": 2024, "pnl": 100.0}],
        self_corr=0.0,
        prod_corr=0.52,
    )
    assert comp["complete"] is True
    assert comp["investability_sharpe"] == pytest.approx(1.45)


# ---------------------------------------------------------------------------
# 3. Daemon Jobs (No Stubs), AutoTaskRunner Schema Fix & Audit Safety
# ---------------------------------------------------------------------------

def test_jobs_handlers_execute_real_pipelines(tmp_path: Path) -> None:
    cfg = load_settings()
    st = StorageManager(db_path=tmp_path / "j.db", config=cfg)

    def _ad() -> DryRunWQBAdapter:
        ad = DryRunWQBAdapter(data_dir=tmp_path, config=cfg)
        ad.attach_storage(st)
        return ad

    handlers = build_handlers(
        adapter_factory=_ad,
        llm_factory=lambda: MockLLMClient(responses=[]),
        cfg=cfg,
        storage=st,
        dry_run=True,
    )
    radar_res = handlers["radar"]({})
    assert "top_opportunities" in radar_res
    enh_res = handlers["enhance"]({"region": "USA", "delay": 1, "universe": "TOP3000", "dataset": "fundamental6", "max_sims": 4})
    assert enh_res["dataset_id"] == "fundamental6"
    dist_res = handlers["distill"]({"region": "USA"})
    assert dist_res["distill"] == "noop_empty"


def test_auto_task_runner_supports_symptom_optimization_and_distill(tmp_path: Path) -> None:
    cfg = load_settings()
    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=cfg)

    # symptom_optimization must validate OptimizationBatchResponse (not FinalReviewResponse!)
    opt_res_path = tmp_path / "opt_res.json"
    opt_task = tmp_path / "tasks" / "opt_task_demo.json"
    opt_task.parent.mkdir(parents=True, exist_ok=True)
    opt_task.write_text(
        json.dumps(
            {
                "task_id": "opt_task_demo",
                "task_type": "symptom_optimization",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "context": {"region": "DEU"},
                "instructions": ["Fill 3+1"],
                "payload": {"parent_alpha": {"alpha_id": "A1"}},
                "output_schema": {},
                "expected_result_path": str(opt_res_path),
            }
        ),
        encoding="utf-8",
    )
    valid_opt = {
        "shared_settings_override": {},
        "slots": [
            {"slot_index": 1, "slot_type": "convergent", "prescription_id": "P1", "tactic_signature": "t1", "expression": "rank(f1)", "rationale": "r1"},
            {"slot_index": 2, "slot_type": "convergent", "prescription_id": "P2", "tactic_signature": "t2", "expression": "zscore(f1)", "rationale": "r2"},
            {"slot_index": 3, "slot_type": "convergent", "prescription_id": "P3", "tactic_signature": "t3", "expression": "ts_rank(f1, 22)", "rationale": "r3"},
            {"slot_index": 4, "slot_type": "exploration", "prescription_id": None, "tactic_signature": "exp", "expression": "hump(rank(f1), hump=0.01)", "rationale": "r4"},
        ],
    }
    runner = AutoTaskRunner(ex, MockLLMClient(responses=[valid_opt]), cfg)
    out = runner.solve(opt_task)
    assert out == opt_res_path and out.is_file()


def test_cli_ingest_audit_never_auto_blues(tmp_path: Path) -> None:
    from argparse import Namespace
    from wqb_harness.pipelines.cli.audit import handle_ingest_audit

    db = tmp_path / "audit.db"
    st = _mkdb(tmp_path, "audit.db")
    _seed_alpha(st, "AUD1", "rank(f1)", sharpe=2.1, prod_corr=0.45)

    ex = TaskExchange(tasks_dir=tmp_path / "tasks", config=CFG)
    res_path = tmp_path / "audit_result_demo.json"
    task_path = tmp_path / "tasks" / "audit_task_demo.json"
    task_path.parent.mkdir(parents=True, exist_ok=True)
    task_path.write_text(
        json.dumps(
            {
                "task_id": "audit_task_demo",
                "task_type": "final_audit",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "context": {"region": "DEU", "dataset_id": "ds1", "rejected_items": []},
                "instructions": ["Audit"],
                "payload": {
                    "candidates": [
                        {
                            "alpha_id": "AUD1",
                            "expression": "rank(f1)",
                            "tier": 2,
                            "metrics": {"sharpe": 2.1, "fitness": 1.9, "prod_corr": 0.45},
                        }
                    ]
                },
                "output_schema": {},
                "expected_result_path": str(res_path),
            }
        ),
        encoding="utf-8",
    )
    res_path.write_text(
        json.dumps(
            {
                "reviews": [
                    {
                        "alpha_id": "AUD1",
                        "review": {
                            "economic_explanation": "测试解释",
                            "high_value_meaning": "高值做多",
                            "long_short_rationale": "多空逻辑",
                            "counter_arguments_and_risks": ["风险1", "风险2"],
                            "verdict": "RECOMMEND",
                            "platform_description": "Concise English test description.",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    args = Namespace(
        dry_run=True,
        db_path=str(db),
        result=str(res_path),
        task=str(task_path),
    )
    rep = handle_ingest_audit(args, CFG, ex, tmp_path / "reports")
    assert rep.marked_blue_count == 0
    assert rep.items[0].status == "PENDING_REVIEW"


# ---------------------------------------------------------------------------
# 4. Library Selector, Controlled Stepwise Sweep & ATOM Locks
# ---------------------------------------------------------------------------

def test_library_selector_ranks_rich_healthy_above_dead(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    with st._connect() as conn:
        for idx, desc in enumerate(
            ["Revenue growth", "Debt ratio", "Free cash flow", "Analyst target", "Trading volume"]
        ):
            conn.execute(
                "INSERT INTO datafields_cache "
                "(region,delay,universe,instrument_type,dataset_id,field_id,field_type,coverage,description,user_count,alpha_count,updated_at) "
                "VALUES('DEU',1,'TOP500','EQUITY','rich_ds',?,'MATRIX',0.9,?,10,20,datetime('now'))",
                (f"rf_{idx}", desc),
            )
        conn.execute(
            "INSERT INTO datafields_cache "
            "(region,delay,universe,instrument_type,dataset_id,field_id,field_type,coverage,description,user_count,alpha_count,updated_at) "
            "VALUES('DEU',1,'TOP500','EQUITY','dead_ds','df_0','MATRIX',0.9,'Dead field',100,900,datetime('now'))"
        )
    for i in range(10):
        _seed_alpha(st, f"DEAD_{i}", f"rank(df_{i})", sharpe=0.0, dataset="dead_ds")

    ranked = score_datasets(st, region="DEU", delay=1, cfg=CFG)
    assert ranked[0]["dataset_id"] == "rich_ds"
    assert any(r["dataset_id"] == "dead_ds" and r["health_status"] == "DEAD_OR_LOW_SIGNAL" for r in ranked)
    md = format_library_ranking_md(ranked, region="DEU", delay=1)
    assert "rich_ds" in md


def test_settings_sweep_stage1_dedup_and_single_axis_batches(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds1"), ("f3", "MATRIX", "ds1"), ("f4", "MATRIX", "ds1")])
    shared_pnl = _pnl(n=80, seed=11)
    _seed_alpha(st, "P1", "rank(f1)", sharpe=1.20, dataset="ds1", pnl=shared_pnl)
    _seed_alpha(st, "P1_DUP", "rank(f2)", sharpe=1.10, dataset="ds1", pnl=shared_pnl)  # corr=1.0 -> dropped!
    _seed_alpha(st, "P2_NEG", "rank(f3)", sharpe=-1.15, dataset="ds1", pnl=_pnl(n=80, seed=99))  # negative -> auto reverse!

    reps = select_stage1_representatives(st, region="DEU", delay=1, dataset_id="ds1", max_pair_corr=0.50)
    rep_ids = [r["alpha_id"] for r in reps]
    assert "P1" in rep_ids and "P1_DUP" not in rep_ids
    assert "P2_NEG" in rep_ids
    neg_rep = next(r for r in reps if r["alpha_id"] == "P2_NEG")
    assert neg_rep["needs_reverse"] is True

    # Build controlled decay sweep across 2 reps * 4 decays = 8 -> 2 Exact-4 batches (all sharing settings!)
    # Need 4 prototypes for Exact-4 per decay value; test with 4 distinct prototypes
    _seed_alpha(st, "P3", "rank(f4)", sharpe=1.05, dataset="ds1", pnl=_pnl(n=80, seed=200))
    _seed_alpha(st, "P4", "zscore(f1)", sharpe=1.02, dataset="ds1", pnl=_pnl(n=80, seed=300))
    res = build_stepwise_sweep_wave(st, region="DEU", delay=1, dataset_id="ds1", axis="decay", cfg=CFG)
    assert res["summary"]["batches"] == 4
    assert all(len(b["expressions"]) == 4 for b in res["batches"])
    assert all(b["rule"] == "sweep_decay" for b in res["batches"])


def test_atom_single_dataset_lock_enforced_in_compiler_and_evolve(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [
        ("f1", "MATRIX", "ds_a"), ("f2", "MATRIX", "ds_a"),
        ("f3", "MATRIX", "ds_b"), ("f4", "MATRIX", "ds_b"),
    ])
    mixed_spec = {
        "spec_name": "mixed",
        "region": "DEU",
        "universe": "TOP500",
        "delay": 1,
        "dataset_id": "ds_a",
        "pillars": {"a": ["f1", "f2"], "b": ["f3", "f4"]},
        "templates": ["standalone_rank"],
        "grid": {"decay": [3], "neutralization": ["INDUSTRY"], "truncation": [0.03]},
    }
    with pytest.raises(hc.SpecValidationError, match="ATOM single-dataset lock"):
        hc.compile_spec(mixed_spec, storage=st, cfg=CFG)

    # Explicit unlock succeeds
    unlocked = hc.compile_spec({**mixed_spec, "allow_cross_dataset": True}, storage=st, cfg=CFG)
    assert unlocked["summary"]["total_batches"] == 1

    # Rule B under ATOM lock keeps intra-dataset pairs only (never mixes ds_a with ds_b)
    _seed_alpha(st, "A1", "rank(f1)", sharpe=1.10, dataset="ds_a", pnl=_pnl(seed=1))
    _seed_alpha(st, "A2", "rank(f2)", sharpe=1.05, dataset="ds_a", pnl=_pnl(seed=50))
    _seed_alpha(st, "B1", "rank(f3)", sharpe=1.20, dataset="ds_b", pnl=_pnl(seed=99))
    pairs = evolve_mod.rule_b_ortho_pairs(st, region="DEU", cfg=CFG)
    assert pairs and all(p["dataset_id"] == "ds_a" for p in pairs)


def test_payout_ranker_emits_portfolio_health_and_op_complexity(tmp_path: Path) -> None:
    st = _mkdb(tmp_path)
    _seed_fields(st, [("f1", "MATRIX", "ds1"), ("f2", "MATRIX", "ds2")])
    _seed_alpha(st, "A1", "rank(f1)", sharpe=2.1, dataset="ds1", prod_corr=0.45, pnl=_pnl(seed=10))
    _seed_alpha(st, "A2", "rank(f2)", sharpe=1.9, dataset="ds2", prod_corr=0.48, pnl=_pnl(seed=99))
    res = pr.rank_payout(st, region="DEU", cfg=CFG, top_n=4, max_pair_corr=0.50)
    ph = res["portfolio_health"]
    assert ph["selected_count"] == 2
    assert ph["combined_equal_risk_sharpe"] is not None
    assert "value_factor_diversity" in ph
    assert res["selected"][0]["distinct_ops"] == 1
    assert "Mean Pairwise Corr" in res["report"]


def test_field_prober_extended_steps_5_and_6(tmp_path: Path) -> None:
    batch_ext = build_field_probe_extended_batch("f_test", is_vector=False)
    assert len(batch_ext) == 4 and "abs(f_test) > 1" in batch_ext[0]
    st = _mkdb(tmp_path)
    adapter = DryRunWQBAdapter(data_dir=tmp_path, config=CFG)
    adapter.attach_storage(st)
    prober = FieldProberPipeline(adapter, st, config=CFG)
    summary = prober.run(
        region="USA", delay=1, universe="TOP3000", dataset_id="fundamental6",
        budget=SimBudgetTracker(8), limit_fields=1, include_extended=True,
    )
    assert summary.sims_spent == 8
    assert summary.profiles[0].bounds_gt1_ratio is not None
    assert summary.profiles[0].negative_ratio is not None


def test_new_cli_subcommands_smoke(tmp_path: Path, capsys) -> None:
    db = tmp_path / "cli_new.db"
    st = _mkdb(tmp_path, "cli_new.db")
    _seed_fields(st, [("f1", "MATRIX", "ds1")])
    _seed_alpha(st, "A1", "rank(f1)", sharpe=2.0, dataset="ds1", prod_corr=0.45, pnl=_pnl(seed=1))

    assert harness_main(["select-library", "--db-path", str(db), "--region", "DEU"]) == 0
    assert "ds1" in capsys.readouterr().out

    assert harness_main(["compress-expr", "--expr", "rank(zscore(f1))"]) == 0
    assert "COMPRESSED: rank(f1)" in capsys.readouterr().out

    assert harness_main(["portfolio-health", "--db-path", str(db), "--region", "DEU"]) == 0
    ph_out = json.loads(capsys.readouterr().out)
    assert ph_out["portfolio_health"]["selected_count"] == 1

    out_wave = tmp_path / "sw.json"
    assert harness_main(["settings-sweep", "--db-path", str(db), "--region", "DEU", "--out", str(out_wave)]) == 0
    assert out_wave.is_file()
