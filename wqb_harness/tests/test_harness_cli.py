"""Unit tests for Task 2: Zero-Key Harness CLI (handbooks, prepare/ingest seeds & audit)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from wqb_harness.core.config import PACKAGE_ROOT
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange
from wqb_harness.core.wqb_adapter import WQBAdapter
from wqb_harness.pipelines.harness_cli import main as harness_main


def test_root_handbooks_exist_within_size_limit_and_point_to_agents() -> None:
    """AGENTS.md is the single source of truth; the other files only point at it.

    CLAUDE.md was a Claude-Code-only pointer with no reference from any code path, and
    it duplicated a statement the runbook already makes, so it was removed rather than
    left to drift.
    """
    agents = PACKAGE_ROOT / "AGENTS.md"
    skill = PACKAGE_ROOT / "SKILL.md"

    assert agents.is_file()
    assert skill.is_file()
    assert agents.stat().st_size <= 3072
    assert "AGENTS.md" in skill.read_text(encoding="utf-8")
    assert not (PACKAGE_ROOT / "CLAUDE.md").exists(), (
        "CLAUDE.md was retired; keep AGENTS.md as the only entry point"
    )


def test_prepare_and_ingest_seeds_hygiene_vec_expansion_and_90d_ban(tmp_path: Path) -> None:
    db_path = tmp_path / "dry.db"
    tasks_dir = tmp_path / "tasks"
    reports_dir = tmp_path / "reports"

    # Mark fund_capex as banned within 90 days in DB
    storage = StorageManager(db_path=db_path)
    recent = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    storage.record_submitted_field_usage(region="USA", field_ids=["fund_capex"], alpha_id="OS_BAN", submitted_at=recent)

    # 1. prepare-seeds
    rc = harness_main(
        [
            "prepare-seeds",
            "--region", "USA",
            "--delay", "1",
            "--universe", "TOP3000",
            "--dataset", "fundamental6",
            "--max-field-batches", "1",
            "--dry-run",
            "--db-path", str(db_path),
            "--tasks-dir", str(tasks_dir),
            "--reports-dir", str(reports_dir),
        ]
    )
    assert rc == 0

    exchange = TaskExchange(tasks_dir=tasks_dir)
    pending = exchange.list_pending_tasks()
    assert len(pending) == 1
    env = exchange.load_envelope(pending[0])

    # Verify fields payload has STRICTLY id and description only, and excludes banned & low-coverage fields
    sent_fields = env.payload["fields"]
    sent_ids = {f["id"] for f in sent_fields}
    assert "fund_capex" not in sent_ids
    assert "fund_sparse" not in sent_ids
    for item in sent_fields:
        assert set(item.keys()) == {"id", "description"}

    # 2. Host writes seed_result JSON with AST alias + bare VECTOR field + banned field
    result_path = Path(env.expected_result_path)
    result_path.write_text(
        json.dumps(
            {
                "signals": [
                    {
                        "expression": "ts_avg(fund_vec_rev, window=5) / fund_assets",
                        "hypothesis": "Segment revenue productivity",
                        "economic_mechanism": "Revenue efficiency",
                        "fields": ["fund_vec_rev", "fund_assets"],
                    },
                    {
                        "expression": "rank(fund_capex / fund_assets)",
                        "hypothesis": "Should be blocked by 90d ban",
                        "economic_mechanism": "Capex",
                        "fields": ["fund_capex", "fund_assets"],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    rc2 = harness_main(
        [
            "ingest-seeds",
            "--result", str(result_path),
            "--dry-run",
            "--db-path", str(db_path),
            "--tasks-dir", str(tasks_dir),
            "--reports-dir", str(reports_dir),
        ]
    )
    assert rc2 == 0

    # Verify 3 expanded scalar vector seeds persisted, banned seed dropped, and task pair archived
    seeds = storage.fetch_pending_seeds(region="USA", delay=1, universe="TOP3000", dataset_id="fundamental6")
    assert len(seeds) == 3
    assert all("ts_mean(vec_" in s["expression"] for s in seeds)
    assert exchange.list_pending_tasks() == []


def test_prepare_and_ingest_audit_enforces_2_risks_and_exports_reports(tmp_path: Path) -> None:
    db_path = tmp_path / "dry.db"
    tasks_dir = tmp_path / "tasks"
    reports_dir = tmp_path / "reports"

    # Seed 4 bare signals -> enhance 4 sims -> prepare-audit 4 sims
    storage = StorageManager(db_path=db_path)
    for expr in [
        "fund_ebitda / fund_assets",
        "fund_sales / fund_assets",
        "fund_cash / fund_assets",
        "(fund_cash - fund_debt) / fund_assets",
    ]:
        storage.insert_seed_signal(
            region="USA", delay=1, universe="TOP3000", category="fundamental",
            dataset_id="fundamental6", expression=expr, hypothesis="h", fields=["fund_assets"],
        )

    assert (
        harness_main(
            [
                "enhance",
                "--region", "USA", "--delay", "1", "--universe", "TOP3000",
                "--dataset", "fundamental6", "--max-sims", "4", "--dry-run",
                "--db-path", str(db_path), "--tasks-dir", str(tasks_dir), "--reports-dir", str(reports_dir),
            ]
        )
        == 0
    )

    assert (
        harness_main(
            [
                "prepare-audit",
                "--region", "USA", "--dataset", "fundamental6", "--max-sims", "4",
                "--skip-prod-corr", "--dry-run",
                "--db-path", str(db_path), "--tasks-dir", str(tasks_dir), "--reports-dir", str(reports_dir),
            ]
        )
        == 0
    )

    exchange = TaskExchange(tasks_dir=tasks_dir)
    audit_tasks = list(tasks_dir.glob("audit_task_*.json"))
    assert len(audit_tasks) == 1
    env = exchange.load_envelope(audit_tasks[0])
    result_path = Path(env.expected_result_path)
    survivors = env.payload["candidates"]
    assert len(survivors) >= 1

    # Invalid result with < 2 risks must fail with exit code 3
    result_path.write_text(
        json.dumps(
            {
                "reviews": [
                    {
                        "alpha_id": survivors[0]["alpha_id"],
                        "review": {
                            "economic_explanation": "x",
                            "high_value_meaning": "y",
                            "long_short_rationale": "z",
                            "counter_arguments_and_risks": ["only one risk"],
                            "verdict": "RECOMMEND",
                            "platform_description": "desc",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    assert (
        harness_main(
            [
                "ingest-audit", "--result", str(result_path), "--dry-run",
                "--db-path", str(db_path), "--tasks-dir", str(tasks_dir), "--reports-dir", str(reports_dir),
            ]
        )
        == 3
    )

    # Valid result with >= 2 risks succeeds and exports MD + CSV without submit_alpha
    assert not hasattr(WQBAdapter, "submit_alpha")
    result_path.write_text(
        json.dumps(
            {
                "reviews": [
                    {
                        "alpha_id": c["alpha_id"],
                        "review": {
                            "economic_explanation": "基本面效率因子",
                            "high_value_meaning": "高值代表高资本回报",
                            "long_short_rationale": "做多高效公司做空低效公司",
                            "counter_arguments_and_risks": ["行业周期偏置风险", "会计口径变化风险"],
                            "verdict": "RECOMMEND",
                            "platform_description": "Operating efficiency factor normalized by assets.",
                        },
                    }
                    for c in survivors
                ]
            }
        ),
        encoding="utf-8",
    )
    assert (
        harness_main(
            [
                "ingest-audit", "--result", str(result_path), "--dry-run",
                "--db-path", str(db_path), "--tasks-dir", str(tasks_dir), "--reports-dir", str(reports_dir),
            ]
        )
        == 0
    )

    assert len(list(reports_dir.glob("phase2_review_USA_fundamental6_*.md"))) == 1
    assert len(list(reports_dir.glob("phase2_review_USA_fundamental6_*.csv"))) == 1


def test_full_9_step_zero_key_dry_run_closed_loop(tmp_path: Path) -> None:
    """End-to-end 9-step zero-Key closed-loop drill:
    prepare-seeds -> ingest-seeds -> enhance(12) -> prepare-optimize -> ingest-optimize(4)
    -> prepare-distill -> ingest-distill -> prepare-audit(4) -> ingest-audit -> status + KB hit check.
    """
    import shutil
    from wqb_harness.core.kb_store import KBStore

    db_path = tmp_path / "closed_loop_dry.db"
    tasks_dir = tmp_path / "tasks"
    reports_dir = tmp_path / "reports"
    kb_dir = tmp_path / "kb"
    (kb_dir / "playbooks").mkdir(parents=True)
    shutil.copy2(
        PACKAGE_ROOT / "kb" / "playbooks" / "GLOBAL_general.md",
        kb_dir / "playbooks" / "GLOBAL_general.md",
    )

    common = [
        "--dry-run",
        "--db-path", str(db_path),
        "--tasks-dir", str(tasks_dir),
        "--reports-dir", str(reports_dir),
        "--kb-dir", str(kb_dir),
    ]
    exchange = TaskExchange(tasks_dir=tasks_dir)

    # Step 1: prepare-seeds
    assert (
        harness_main(
            ["prepare-seeds", "--region", "USA", "--delay", "1", "--universe", "TOP3000",
             "--dataset", "fundamental6", "--category", "fundamental", "--max-field-batches", "1", *common]
        )
        == 0
    )
    seed_task = list(tasks_dir.glob("seed_task_*.json"))[0]
    seed_env = exchange.load_envelope(seed_task)
    Path(seed_env.expected_result_path).write_text(
        json.dumps(
            {
                "signals": [
                    {"expression": "fund_ebitda / fund_assets", "hypothesis": "ROA", "economic_mechanism": "Profitability", "fields": ["fund_ebitda", "fund_assets"]},
                    {"expression": "fund_sales / fund_assets", "hypothesis": "Turnover", "economic_mechanism": "Efficiency", "fields": ["fund_sales", "fund_assets"]},
                    {"expression": "(fund_cash - fund_debt) / fund_assets", "hypothesis": "Net cash", "economic_mechanism": "Safety", "fields": ["fund_cash", "fund_debt", "fund_assets"]},
                    {"expression": "fund_vec_rev / fund_assets", "hypothesis": "Segment intensity", "economic_mechanism": "Growth", "fields": ["fund_vec_rev", "fund_assets"]},
                ]
            }
        ),
        encoding="utf-8",
    )

    # Step 2: ingest-seeds
    assert harness_main(["ingest-seeds", "--result", seed_env.expected_result_path, *common]) == 0

    # Step 3: enhance --max-sims 12
    assert (
        harness_main(
            ["enhance", "--region", "USA", "--delay", "1", "--universe", "TOP3000",
             "--dataset", "fundamental6", "--max-sims", "12", *common]
        )
        == 0
    )

    # Step 4: prepare-optimize
    assert (
        harness_main(
            ["prepare-optimize", "--region", "USA", "--dataset", "fundamental6", "--category", "fundamental", *common]
        )
        == 0
    )
    opt_task = list(tasks_dir.glob("opt_task_*.json"))[0]
    opt_env = exchange.load_envelope(opt_task)
    parent_expr = opt_env.payload["parent_alpha"]["expression"]
    allowed_pid = opt_env.context["allowed_prescription_ids"][0]
    symptom_code = opt_env.context["primary_symptom"]

    Path(opt_env.expected_result_path).write_text(
        json.dumps(
            {
                "shared_settings_override": {},
                "slots": [
                    {
                        "slot_index": 1,
                        "slot_type": "convergent",
                        "prescription_id": allowed_pid,
                        "tactic_signature": "winsorize_std3+group_rank_ind",
                        "expression": f"group_rank(winsorize({parent_expr}, std=3), industry)",
                        "rationale": "Apply winsorize + industry group_rank to stabilize variance",
                    },
                    {
                        "slot_index": 2,
                        "slot_type": "convergent",
                        "prescription_id": allowed_pid,
                        "tactic_signature": "winsorize_std4+ts_decay_6",
                        "expression": f"ts_decay_linear(winsorize({parent_expr}, std=4), 6)",
                        "rationale": "Mild winsorize + decay smoothing",
                    },
                    {
                        "slot_index": 3,
                        "slot_type": "convergent",
                        "prescription_id": allowed_pid,
                        "tactic_signature": "winsorize_std3+rank",
                        "expression": f"rank(winsorize({parent_expr}, std=3))",
                        "rationale": "Cross-sectional rank after outlier clipping",
                    },
                    {
                        "slot_index": 4,
                        "slot_type": "exploration",
                        "prescription_id": None,
                        "tactic_signature": "explore_cash_overlay",
                        "expression": f"winsorize({parent_expr}, std=3) + rank(fund_cash / fund_assets)",
                        "rationale": "Controlled exploration adding net cash confirmation",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    # Step 5: ingest-optimize --max-sims 4 (runs the batch + Delta Gate)
    assert (
        harness_main(["ingest-optimize", "--result", opt_env.expected_result_path, "--max-sims", "4", *common]) == 0
    )

    # Step 6: prepare-distill
    assert harness_main(["prepare-distill", "--region", "USA", "--dataset", "fundamental6", *common]) == 0
    distill_task = list(tasks_dir.glob("distill_task_*.json"))[0]
    distill_env = exchange.load_envelope(distill_task)
    first_bt = distill_env.payload["breakthroughs"][0]
    Path(distill_env.expected_result_path).write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "run_id": first_bt["run_id"],
                        "title": "USA基本面去极值+行业分位提效",
                        "symptom": symptom_code,
                        "tactic_signature": "winsorize_std3+group_rank_ind",
                        "operator_pattern": "group_rank(winsorize({x}, std=3), industry)",
                        "evidence": "Dry-run breakthrough passed Delta Gate Condition B (+0.35 Sharpe, +3.0 bps Margin)",
                        "boundary": "Avoid when settings.neutralization is already INDUSTRY",
                        "target_scope": "region_category",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # Step 7: ingest-distill -> verify Layer 1 playbook file written & immediately hit by next KB query!
    assert harness_main(["ingest-distill", "--result", distill_env.expected_result_path, *common]) == 0
    kb = KBStore(kb_dir=kb_dir)
    qres = kb.retrieve_for_symptom("USA", "fundamental", symptom_code)
    assert qres.layer1_hits >= 1
    assert any(p.tactic_signature == "winsorize_std3+group_rank_ind" for p in qres.prescriptions)

    # Step 8: prepare-audit --max-sims 4 -> write audit_result -> ingest-audit
    assert (
        harness_main(
            ["prepare-audit", "--region", "USA", "--dataset", "fundamental6",
             "--max-sims", "4", "--skip-prod-corr", *common]
        )
        == 0
    )
    audit_task = list(tasks_dir.glob("audit_task_*.json"))[0]
    audit_env = exchange.load_envelope(audit_task)
    Path(audit_env.expected_result_path).write_text(
        json.dumps(
            {
                "reviews": [
                    {
                        "alpha_id": c["alpha_id"],
                        "review": {
                            "economic_explanation": "基本面效率因子经去极值与行业排名稳定化",
                            "high_value_meaning": "值越大代表行业内资本回报率越靠前",
                            "long_short_rationale": "做多行业头部盈利质量标的，做空尾部低效标的",
                            "counter_arguments_and_risks": [
                                "行业内头部集中度变化可能削弱截面区分度",
                                "季度财报重述或一次性项目可能造成短期回撤",
                            ],
                            "verdict": "RECOMMEND",
                            "platform_description": "Industry-ranked fundamental efficiency factor with std=3 winsorization.",
                        },
                    }
                    for c in audit_env.payload["candidates"]
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert harness_main(["ingest-audit", "--result", audit_env.expected_result_path, *common]) == 0

    # Step 9: status
    assert harness_main(["status", "--region", "USA", "--dataset", "fundamental6", *common]) == 0
    assert len(list(reports_dir.glob("phase2_review_USA_fundamental6_*.md"))) == 1
    assert len(list(reports_dir.glob("phase2_review_USA_fundamental6_*.csv"))) == 1
    assert exchange.list_pending_tasks() == []

