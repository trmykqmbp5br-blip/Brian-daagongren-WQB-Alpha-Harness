"""Unit tests for Phase C: wq-alpha-research Decision Tree, HTML/Water Forum Cleaner, and Memory Graph."""
from __future__ import annotations

import json
from pathlib import Path

from wqb_harness.core.config import PACKAGE_ROOT
from wqb_harness.core.forum_cleaner import (
    clean_forum_post_deterministic, is_water_comment, strip_html_to_text,
)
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


# --- v2 KB cleaning regression tests (7) ---
def test_html_table_heading_and_pre_code_preserved() -> None:
    from wqb_harness.core.forum_cleaner import strip_html_to_text
    html = (
        "<h2>Deep Dive</h2>"
        "<table><tr><th>Region</th><th>Bonus</th></tr><tr><td>DEU</td><td>1.8x</td></tr></table>"
        "<pre><code>def alpha(x):\n    return ts_rank(x, 20)</code></pre>"
        "<p>Inline <code>group_rank(x, subindustry)</code> stays inline.</p>"
    )
    md = strip_html_to_text(html)
    assert "## Deep Dive" in md
    assert "| Region | Bonus |" in md and "| --- | --- |" in md
    assert "```" in md
    assert "def alpha(x):\n    return ts_rank(x, 20)" in md
    assert "Inline `group_rank(x, subindustry)` stays inline." in md


def test_long_post_not_truncated_at_2000_chars(tmp_path: Path) -> None:
    kb = KBStore(kb_dir=tmp_path / "kb")
    syncer = KBSyncManager(kb)
    long_body = "长期方法论正文段落，讲解完整工作流与风控细节。" * 300  # ~6900 chars
    kb.upsert_community_item(
        item_id="long1", title="Long workflow deep dive", qa_summary=long_body,
        symptom_tags="WORKFLOW_AGENT", vote_count=12, is_cleaned=0,
    )
    stats = syncer.auto_clean_community_corpus()
    assert stats["cleaned_kept"] == 1
    notes = list((tmp_path / "kb" / "memory" / "forum_insights").glob("forum_long1_*.md"))
    assert len(notes) == 1
    text = notes[0].read_text(encoding="utf-8")
    assert len(long_body) > 6000
    assert "...内容超过" not in text
    assert long_body[:200] in text


def test_truncate_at_structure_boundary_never_breaks_code_fence() -> None:
    from wqb_harness.core.forum_cleaner import truncate_at_structure_boundary
    text = ("## Intro\n" + "背景介绍段落。" * 20 + "\n\n```python\n"
           + "\n".join(f"line_{i} = {i}" for i in range(60)) + "\n```\n\n## Outro\n"
           + "结语段落。" * 20)
    out = truncate_at_structure_boundary(text, 500)
    assert out.count("```") % 2 == 0
    assert "已按结构边界截断" in out or "已截断" in out
    assert len(out) < len(text)


def test_zero_vote_workflow_post_without_code_is_kept_and_compiled(tmp_path: Path) -> None:
    kb = KBStore(kb_dir=tmp_path / "kb")
    syncer = KBSyncManager(kb)
    body = ("This post explains the agent workflow and MCP harness in detail, including "
            "concurrency control, 429 backoff, and multi-thread rate limits, with enough "
            "substantive content to exceed five hundred characters so it passes the long-post "
            "keep rule even with zero votes and no FastExpr code snippets. " * 5)
    kb.upsert_community_item(item_id="wf0", title="Workflow agent guide", qa_summary=body, is_cleaned=0)
    stats = syncer.auto_clean_community_corpus()
    assert stats["cleaned_kept"] == 1
    row = kb._connect_fts().execute("SELECT is_cleaned FROM community_items WHERE item_id='wf0'").fetchone()
    assert row[0] == 1
    notes = list((tmp_path / "kb" / "memory" / "forum_insights").glob("forum_wf0_*.md"))
    assert len(notes) == 1


def test_short_water_and_repetitive_spam_soft_excluded_with_log(tmp_path: Path) -> None:
    kb = KBStore(kb_dir=tmp_path / "kb")
    syncer = KBSyncManager(kb)
    kb.upsert_community_item(item_id="water1", title="Hi", qa_summary="666", is_cleaned=0)
    spam = "\n".join("This is a repeated promotional line about our service." for _ in range(20))
    kb.upsert_community_item(item_id="spam1", title="Repost", qa_summary=spam, is_cleaned=0)
    stats = syncer.auto_clean_community_corpus()
    assert stats["dropped_water"] == 2
    with kb._connect_fts() as conn:
        assert conn.execute("SELECT is_cleaned FROM community_items WHERE item_id='water1'").fetchone()[0] == -1
        assert conn.execute("SELECT COUNT(*) FROM community_fts WHERE item_id='water1'").fetchone()[0] == 0
    log = (tmp_path / "kb" / "external" / "clean_excluded.jsonl").read_text(encoding="utf-8")
    assert "body_too_short_or_water" in log and "high_line_repetition" in log


def test_duplicate_repost_is_deduplicated(tmp_path: Path) -> None:
    from wqb_harness.core.forum_cleaner import compute_content_fingerprint
    kb = KBStore(kb_dir=tmp_path / "kb")
    syncer = KBSyncManager(kb)
    body = ("深度搬运文章内容：讲解 dataset 覆盖率、字段回填与 vector 矩阵用法，"
            "这段正文超过一百二十字符用于触发归一化指纹去重逻辑。" * 6)
    assert compute_content_fingerprint(body)
    kb.upsert_community_item(item_id="orig", title="Original", qa_summary=body, symptom_tags="DATA_EXPLORATION", is_cleaned=0)
    kb.upsert_community_item(item_id="copy", title="Reposted copy", qa_summary=body, symptom_tags="DATA_EXPLORATION", is_cleaned=0)
    stats = syncer.auto_clean_community_corpus()
    assert stats["dropped_duplicate"] == 1
    assert stats["cleaned_kept"] == 1
    with kb._connect_fts() as conn:
        assert conn.execute("SELECT is_cleaned FROM community_items WHERE item_id='copy'").fetchone()[0] == -1


def test_force_reclean_rebuilds_previously_truncated_notes(tmp_path: Path) -> None:
    kb = KBStore(kb_dir=tmp_path / "kb")
    syncer = KBSyncManager(kb)
    long_body = "".join(f"第{i}段：验证 force_reclean 对该帖无损刷新，并记录完整上下文。\n" for i in range(120))
    kb.upsert_community_item(item_id="old1", title="Old truncated note", qa_summary=long_body,
                             symptom_tags="ROBUSTNESS_AUDIT", vote_count=9, is_cleaned=1)
    notes_dir = tmp_path / "kb" / "memory" / "forum_insights"
    notes_dir.mkdir(parents=True, exist_ok=True)
    (notes_dir / "forum_old1_old-truncated-note.md").write_text("## Observations\n- [summary] 旧截断残篇...", encoding="utf-8")
    stats = syncer.auto_clean_community_corpus(force_reclean=True)
    assert stats["cleaned_kept"] == 1
    note = (notes_dir / "forum_old1_old-truncated-note.md").read_text(encoding="utf-8")
    assert "旧截断残篇" not in note
    assert long_body[:100] in note
    assert "...内容超过" not in note


# --- v2 fix regression tests (3 issues) ---
def test_incremental_dedup_loads_historical_fingerprints(tmp_path: Path) -> None:
    """Incremental kb-sync must dedup new items against already-cleaned history."""
    from wqb_harness.core.forum_cleaner import compute_content_fingerprint
    kb = KBStore(kb_dir=tmp_path / "kb")
    syncer = KBSyncManager(kb)
    # Historical post already cleaned, with a long body that has a fingerprint.
    hist_body = ("历史已清洗长文：详解数据集字段回填与覆盖率技巧。" * 6)
    assert compute_content_fingerprint(hist_body)
    kb.upsert_community_item(item_id="hist1", title="Historical", qa_summary=hist_body,
                             symptom_tags="DATA_EXPLORATION", is_cleaned=1)
    # New uncleaned item with identical body -> must be dropped as duplicate.
    kb.upsert_community_item(item_id="new1", title="Repost", qa_summary=hist_body,
                             symptom_tags="DATA_EXPLORATION", is_cleaned=0)
    stats = syncer.auto_clean_community_corpus(force_reclean=False)
    assert stats["dropped_duplicate"] == 1
    assert stats["cleaned_kept"] == 0
    with kb._connect_fts() as conn:
        assert conn.execute("SELECT is_cleaned FROM community_items WHERE item_id='new1'").fetchone()[0] == -1
        assert conn.execute("SELECT is_cleaned FROM community_items WHERE item_id='hist1'").fetchone()[0] == 1


def test_plaintext_water_lines_filtered_and_min_body_chars_effective() -> None:
    """Plain text (no HTML tags) must filter water lines; min_body_chars must be honored."""
    # A: water lines are removed even from pure plain text.
    txt = strip_html_to_text("Real technical content about ts_rank and group neutralisation.\n感谢分享\n666\n顶\n学习了")
    assert "感谢分享" not in txt and "666" not in txt and "顶" not in txt and "学习了" not in txt
    assert "Real technical content" in txt
    # B: min_body_chars parameter is the hard floor, not a hardcoded 60.
    short = "x" * 24
    r = clean_forum_post_deterministic(title="t", body=short, vote_count=0, min_body_chars=25)
    assert r.keep is False and r.drop_reason == "body_too_short_or_water"
    # A 30-char post passes the 25 floor but, with no tags/code and only 1 vote,
    # is still chatter (long_post_keep_chars guard). With enough votes it is kept.
    body30 = "y" * 30
    r2 = clean_forum_post_deterministic(title="t", body=body30, vote_count=0, min_body_chars=25)
    assert r2.keep is False
    r3 = clean_forum_post_deterministic(title="t", body=body30, vote_count=9, min_body_chars=25)
    assert r3.keep is True


def test_pre_with_nested_p_div_keeps_newlines() -> None:
    """Zendesk <pre> with nested <p>/<div> code lines must stay multi-line."""
    html = ("<pre><p>import sys</p><div>import os</div><p>print(sys, os)</p></pre>")
    md = strip_html_to_text(html)
    assert "```" in md
    assert "import sys" in md and "import os" in md
    assert "import sysimport os" not in md.replace("\n", "") or "import sys\nimport os" in md
    # Explicitly assert the two code lines are separated by a newline.
    code_part = md.split("```")[1]
    assert "import sys\nimport os" in code_part
