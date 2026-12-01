"""Unit tests for Phase C: wq-alpha-research Decision Tree, HTML/Water Forum Cleaner, and Memory Graph."""
from __future__ import annotations

import json
from pathlib import Path

from wqb_harness.core.config import PACKAGE_ROOT
from wqb_harness.core.forum_cleaner import clean_forum_post_deterministic, is_water_comment
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.kb_sync import KBSyncManager
from wqb_harness.core.storage import StorageManager
from wqb_harness.core.task_exchange import TaskExchange
from wqb_harness.pipelines.delta_distiller import DeltaDistillerPipeline


def test_wq_alpha_research_decision_tree_loaded_and_free_of_submit_code() -> None:
    kb = KBStore(kb_dir=PACKAGE_ROOT / "kb")
    master_md = kb.read_markdown_doc("decision_trees/MASTER_DECISION_TREE.md")
    presc_md = kb.read_markdown_doc("decision_trees/SYMPTOM_PRESCRIPTIONS.md")

    assert "[[HIGH_TURNOVER]]" in master_md
    assert "submit_alpha" not in master_md
    assert "/submit" not in presc_md

    dt_entries = kb.load_playbook_file(PACKAGE_ROOT / "kb" / "decision_trees" / "SYMPTOM_PRESCRIPTIONS.md")
    assert len(dt_entries) >= 12
    # Symptom previously missing in GLOBAL_general (LOW_FITNESS) now hits Decision Tree in Layer 1!
    res = kb.retrieve_for_symptom("USA", "fundamental", "LOW_FITNESS")
    assert res.layer1_hits >= 2
    assert any(p.prescription_id.startswith("DT-WQR-") for p in res.prescriptions)


def test_forum_cleaner_strips_html_drops_water_and_extracts_fastexpr_and_symptoms(tmp_path: Path) -> None:
    assert is_water_comment("感谢楼主分享！！！") is True
    assert is_water_comment("666") is True

    # Pure low-vote water thread -> rejected
    water = clean_forum_post_deterministic(
        title="<p>大家好新人报到</p>",
        body="<div>今天刚注册账号，多多指教！</div>",
        comments=["顶", "欢迎新人"],
        vote_count=1,
    )
    assert water.keep is False

    # High-SNR HTML post with water comments -> HTML stripped, water comments removed, code & tags extracted
    good = clean_forum_post_deterministic(
        title="<h2>解决 HIGH_TURNOVER 换手率过高的实用算子</h2>",
        body="<p>推荐在技术信号外层套 <code>hump(ts_decay_linear(x, 10), hump=0.01)</code> 可以显著提升 fitness。</p><script>bad()</script>",
        comments=["感谢分享！", "实测 group_rank(x, subindustry) 配合 decay=12 也很稳"],
        vote_count=12,
    )
    assert good.keep is True
    assert "<p>" not in good.clean_body and "bad()" not in good.clean_body
    assert "感谢分享" not in good.clean_body
    assert "group_rank(x, subindustry)" in good.clean_body
    assert "HIGH_TURNOVER" in good.symptom_tags
    assert any("hump(" in c for c in good.code_templates)

    # End-to-end KBSync auto_clean_community_corpus
    kb = KBStore(kb_dir=tmp_path / "kb")
    syncer = KBSyncManager(kb)
    kb.upsert_community_item(item_id="water1", title="Hi", qa_summary="感谢分享", vote_count=0, is_cleaned=0)
    kb.upsert_community_item(
        item_id="gold1",
        title="Sub-universe fix",
        qa_summary="<p>Try <code>winsorize(x, std=3)</code> to fix LOW_SUB_UNIVERSE_SHARPE</p>",
        vote_count=8,
        is_cleaned=0,
    )
    stats = syncer.auto_clean_community_corpus()
    assert stats["dropped_water"] == 1
    assert stats["cleaned_kept"] == 1
    assert stats["memory_notes_compiled"] == 1


def test_memory_graph_candidate_vs_two_parent_verified_decision_tree_promotion(tmp_path: Path) -> None:
    storage = StorageManager(db_path=tmp_path / "state.db")
    kb = KBStore(kb_dir=tmp_path / "kb")
    exchange = TaskExchange(tasks_dir=tmp_path / "tasks")
    distiller = DeltaDistillerPipeline(storage, kb, exchange)

    # Record positive breakthroughs across TWO distinct parent alphas (PAR_A and PAR_B)
    r1 = storage.record_optimization_run(
        task_id="t1", region="USA", category="fundamental", dataset_id="fundamental6",
        parent_alpha_id="PAR_A", symptom_code="HIGH_TURNOVER", slot_index=1, slot_type="convergent",
        prescription_id="P1", tactic_signature="hump_decay_combo", child_expression="hump(a, hump=0.01)",
        child_alpha_id="C_A", parent_sharpe=1.1, child_sharpe=1.4, parent_margin_bps=10.0, child_margin_bps=14.0,
        parent_fail_ra_count=1, child_fail_ra_count=0, parent_self_corr=0.2, child_self_corr=0.2,
        delta_gate_passed=True, distilled=False,
    )
    r2 = storage.record_optimization_run(
        task_id="t2", region="USA", category="fundamental", dataset_id="fundamental6",
        parent_alpha_id="PAR_B", symptom_code="HIGH_TURNOVER", slot_index=1, slot_type="convergent",
        prescription_id="P1", tactic_signature="hump_decay_combo", child_expression="hump(b, hump=0.01)",
        child_alpha_id="C_B", parent_sharpe=1.2, child_sharpe=1.5, parent_margin_bps=11.0, child_margin_bps=15.0,
        parent_fail_ra_count=1, child_fail_ra_count=0, parent_self_corr=0.2, child_self_corr=0.2,
        delta_gate_passed=True, distilled=False,
    )
    assert storage.count_distinct_positive_parents(
        region="USA", symptom_code="HIGH_TURNOVER", tactic_signature="hump_decay_combo"
    ) == 2

    task_path = distiller.prepare_distill(region="USA", dataset_id="fundamental6", dry_run=True)
    assert task_path is not None
    env = exchange.load_envelope(task_path)
    res_path = Path(env.expected_result_path)
    res_path.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "run_id": r2,
                        "title": "Hump 缓冲治愈高换手",
                        "symptom": "HIGH_TURNOVER",
                        "tactic_signature": "hump_decay_combo",
                        "operator_pattern": "hump({x}, hump=0.01)",
                        "evidence": "PAR_A & PAR_B 跨双母本验证通过",
                        "boundary": "日频高换手信号适用",
                        "target_scope": "region_category",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    distiller.ingest_distill(result_path=res_path)

    # Because >= 2 distinct parents reproduced it, it must be promoted to verified/ memory AND SYMPTOM_PRESCRIPTIONS.md!
    verified_notes = list((tmp_path / "kb" / "memory" / "verified").glob("*.md"))
    assert len(verified_notes) == 1
    assert "[[MASTER_DECISION_TREE]]" in verified_notes[0].read_text(encoding="utf-8")
    assert (tmp_path / "kb" / "decision_trees" / "SYMPTOM_PRESCRIPTIONS.md").is_file()

def test_forum_cleaner_keeps_platform_fundamentals_without_code_or_votes() -> None:
    # Osmosis / VF / Pyramid are core knowledge — must not be dropped just
    # because a post has no FastExpr code and few votes.
    osmo = clean_forum_post_deterministic(
        title="What are Osmosis Points and how is allocation decided?",
        body="Daily Osmosis Rank and Combined Osmosis measure how submitted alphas are allocated. "
             "The exact mechanics are not public but the score affects VF over the rolling 3-month window.",
        vote_count=0,
    )
    assert osmo.keep is True
    assert "OSMOSIS" in osmo.concept_tags
    assert any("osmosis" in k for k in osmo.keywords)

    pyramid = clean_forum_post_deterministic(
        title="DEU D1 MODEL pyramid multiplier explained",
        body="The DEU D1 MODEL pyramid multiplier is 1.8x. Effective pyramid count determines the bonus.",
        vote_count=1,
    )
    assert pyramid.keep is True
    assert "PYRAMID" in pyramid.concept_tags

    # True water still dropped
    water = clean_forum_post_deterministic(
        title="新人报到", body="大家好，今天刚注册，多多指教！", vote_count=0,
    )
    assert water.keep is False
