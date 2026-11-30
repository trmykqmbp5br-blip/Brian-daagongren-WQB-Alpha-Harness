"""Test wqb-cli community DB field mapping (post_content/vote_num)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from wqb_harness.core.config import load_settings
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.kb_sync import KBSyncManager


def test_import_community_db_maps_post_content_and_votes(tmp_path: Path) -> None:
    # Build a minimal wqb-cli style community DB
    db = tmp_path / "community.db"
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE forum_topics (topic_id TEXT, title TEXT, post_content TEXT, url TEXT, comment_num INTEGER)")
    c.execute("INSERT INTO forum_topics VALUES ('t1', 'SHARPE>2 in USA', 'Use ts_zscore(close,20) then trade_when', 'http://x', 7)")
    c.commit()
    c.close()

    kb = KBStore(kb_dir=tmp_path / "kb", config=load_settings())
    mgr = KBSyncManager(kb, config=load_settings())
    n = mgr.import_sqlite_file(db)
    assert n >= 1
    with kb._connect_fts() as conn:
        rows = conn.execute("SELECT * FROM community_items WHERE item_id = 't1'").fetchall()
    assert len(rows) == 1
    r = dict(rows[0])
    assert "ts_zscore" in r["qa_summary"]
    assert r["comment_count"] == 7

