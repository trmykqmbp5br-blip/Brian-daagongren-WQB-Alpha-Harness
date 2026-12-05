"""补充施工 §1b/§3: KB read 硬截断 + forum_comments 清洗测试。"""
from __future__ import annotations

import sqlite3

import pytest

from wqb_harness.cli import main
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.kb_sync import KBSyncManager


def test_kb_read_rejects_oversized_slice(tmp_path, capsys):
    # A real doc path is not required: validation must happen before any read.
    rc = main(["kb", "read", "some-doc", "--lines", "1:121"])
    err = capsys.readouterr().err
    assert rc == 1
    assert "<= 120 lines" in err


def test_kb_read_accepts_120_line_slice(tmp_path, capsys):
    KBStore()  # ensure store is constructible
    rc = main(["kb", "read", "definitely-missing-doc", "--lines", "1:120"])
    # Missing doc -> rc 1, but never a "slice exceeds" validation error.
    err = capsys.readouterr().err
    assert rc == 1
    assert "slice" not in err


def test_forum_comments_are_curated_and_stitched(tmp_path):
    kb = KBStore(kb_dir=tmp_path / "kb", fts_index_path=tmp_path / "kb.sqlite")
    src = tmp_path / "community.db"
    with sqlite3.connect(str(src)) as conn:
        conn.execute("CREATE TABLE forum_posts (item_id TEXT, title TEXT, body TEXT, vote_count INTEGER)")
        conn.execute("CREATE TABLE forum_comments (post_id TEXT, body TEXT)")
        conn.execute("INSERT INTO forum_posts VALUES ('P1', 'Test', 'sharpe 2.1 ts_delta(close,5) alpha', 10)")
        conn.executemany("INSERT INTO forum_comments VALUES (?, ?)", [
            ("P1", "thanks!"),
            ("P1", "Nice post, but please check LOW_SUB_UNIVERSE_SHARPE with ts_delta(close,5)"),
        ])
    mgr = KBSyncManager(kb)
    n = mgr.import_sqlite_file(src)
    assert n == 1
    assert kb.get_community_comments("P1") == [
        "thanks!",
        "Nice post, but please check LOW_SUB_UNIVERSE_SHARPE with ts_delta(close,5)",
    ]
    stats = mgr.auto_clean_community_corpus(force_reclean=True)
    assert stats["cleaned_kept"] >= 1
    row = kb._connect_fts().execute(
        "SELECT qa_summary FROM community_items WHERE item_id = 'P1'"
    ).fetchone()
    # is_water_comment drops "thanks!" and keeps the substantive comment.
    assert "[精选评论]" in row["qa_summary"]
    assert "thanks!" not in row["qa_summary"]
    assert "LOW_SUB_UNIVERSE_SHARPE" in row["qa_summary"]
