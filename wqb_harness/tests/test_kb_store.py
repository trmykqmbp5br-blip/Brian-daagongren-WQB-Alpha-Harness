"""Unit tests for Task 3: Dual-Layer KBStore (Obsidian MD + SQLite FTS5) & KBSyncManager."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from wqb_harness.core.config import PACKAGE_ROOT
from wqb_harness.core.kb_store import BlockerRule, KBStore, PlaybookEntry
from wqb_harness.core.kb_sync import KBSyncManager
from wqb_harness.core.task_exchange import TaskExchange


def test_global_general_baseline_has_6_prescriptions_parsed_losslessly() -> None:
    kb = KBStore(kb_dir=PACKAGE_ROOT / "kb")
    entries = kb.load_playbook_file(PACKAGE_ROOT / "kb" / "playbooks" / "GLOBAL_general.md")
    assert len(entries) == 6
    symptoms = {e.symptom for e in entries}
    assert symptoms == {
        "LOW_SUB_UNIVERSE_SHARPE",
        "HIGH_TURNOVER",
        "LOW_MARGIN",
        "LOW_2Y_SHARPE",
        "CONCENTRATED_WEIGHT",
        "SELF_CORRELATION",
    }
    p1 = next(e for e in entries if e.prescription_id == "P-GLOBAL-001")
    assert p1.tactic_signature == "winsorize_std3+group_subindustry"
    assert "group_neutralize" in p1.operator_pattern


def test_layer1_priority_layer2_fts5_fallback_ranking_exploration_cap_and_blockers(tmp_path: Path) -> None:
    kb = KBStore(kb_dir=tmp_path / "kb")

    # Add 1 Layer 1 entry (< layer2_fallback_min_layer1=2) -> MUST trigger Layer 2 FTS5 fallback
    kb.append_playbook_entry(
        PlaybookEntry(
            prescription_id="P-USA-001",
            symptom="LOW_MARGIN",
            title="Smooth Decay",
            region="USA",
            category="fundamental",
            tactic_signature="ts_decay_15",
            operator_pattern="rank(ts_decay_linear({x}, 15))",
            evidence="Raises margin by 3 bps",
            boundary="Avoid slow annual ratios",
        )
    )
    # Add a matching Blocker rule
    kb.upsert_blocker_rule(
        BlockerRule(
            region="USA",
            category="fundamental",
            dataset_id="fundamental6",
            symptom="LOW_MARGIN",
            tactic_signature="ts_delta_5",
            fail_streak=3,
            reason="Spikes turnover and destroys margin",
        )
    )

    # Seed 8 Layer 2 community posts matching LOW_MARGIN with varying votes and dates
    for i in range(1, 9):
        kb.upsert_community_item(
            item_id=f"post_{i}",
            source_type="forum",
            title=f"Fixing LOW_MARGIN tip #{i}",
            symptom_tags="LOW_MARGIN",
            keywords=f"margin_fix_{i}",
            qa_summary=f"How to improve low margin bps with smoothing method {i}",
            code_templates=f"ts_decay_linear(x, {5 + i})",
            vote_count=100 if i == 1 else i,
            post_date="2026-10-01" if i == 1 else "2022-01-01",
            is_cleaned=1,
        )

    res = kb.retrieve_for_symptom("USA", "fundamental", "LOW_MARGIN", rng_seed=42)
    assert res.layer1_hits == 1
    assert res.layer2_hits >= 1
    # Total prescriptions strictly capped at max_total_prescriptions_in_task (5)
    assert len(res.prescriptions) == 5
    # First entry is Layer 1, second entry is the highest-vote newest Layer 2 post (post_1)
    assert res.prescriptions[0].prescription_id == "P-USA-001"
    assert res.prescriptions[1].prescription_id == "L2-post_1"
    # Blockers always attached
    assert len(res.blockers) == 1
    assert res.blockers[0].tactic_signature == "ts_delta_5"

    # Verify direct Layer 2 search includes random exploration sampling beyond top_core
    l2_all, explore_cnt = kb.search_layer2(
        "LOW_MARGIN", top_core=5, random_explore=2, rng_seed=42, now=datetime(2026, 11, 30, tzinfo=timezone.utc)
    )
    assert len(l2_all) == 7
    assert explore_cnt == 2
    assert l2_all[0].prescription_id == "L2-post_1"


def test_wqb_cli_missing_degrades_gracefully_and_local_import_plus_zero_key_cleaning(tmp_path: Path) -> None:
    kb = KBStore(kb_dir=tmp_path / "kb")
    syncer = KBSyncManager(kb, which_fn=lambda _cmd: None)

    # 1. Missing wqb_cli must NOT crash
    res = syncer.sync()
    assert res["wqb_cli_found"] is False
    assert "pip install wqb-cli" in res["message"]

    # 2. Local JSON + Markdown import builds FTS5 index
    corpus_dir = tmp_path / "corpus"
    corpus_dir.mkdir()
    (corpus_dir / "forum.json").write_text(
        json.dumps(
            [
                {
                    "id": "f100",
                    "title": "Handling high turnover in fast signals",
                    "body": "Use hump(x, hump=0.01) or ts_decay_linear to lower turnover",
                    "votes": 42,
                    "post_date": "2026-06-15",
                }
            ]
        ),
        encoding="utf-8",
    )
    (corpus_dir / "guide.md").write_text(
        "# Sub-Universe Sharpe Tips\nApply winsorize before group_neutralize for subuniverse stability.\n",
        encoding="utf-8",
    )

    imp_res = syncer.sync(source_dir=corpus_dir)
    assert imp_res["imported_items"] == 2

    # 3. Zero-Key cleaning bridge
    exchange = TaskExchange(tasks_dir=tmp_path / "tasks")
    task_path = syncer.prepare_clean_task(exchange, limit=10)
    assert task_path is not None
    env = exchange.load_envelope(task_path)
    res_path = Path(env.expected_result_path)
    res_path.write_text(
        json.dumps(
            {
                "items": [
                    {
                        "item_id": "f100",
                        "symptom_tags": ["HIGH_TURNOVER"],
                        "keywords": ["hump", "decay"],
                        "qa_summary": "Apply hump(x, hump=0.01) to curb daily turnover spikes.",
                        "code_templates": ["hump({x}, hump=0.01)"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    clean_res = syncer.ingest_clean_result(exchange, res_path)
    assert clean_res["updated_items"] == 1
    assert clean_res["kb_stats"]["layer2_cleaned"] == 1
