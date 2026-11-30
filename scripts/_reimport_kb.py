import sys, pathlib, sqlite3; sys.path.insert(0, ".")
from wqb_harness.core.config import load_settings
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.kb_sync import KBSyncManager
cfg = load_settings()
kb = KBStore(config=cfg)
# clear previously imported community items so we re-import with correct field mapping
with kb._connect_fts() as c:
    c.execute("DELETE FROM community_items")
    c.execute("DELETE FROM community_fts")
mgr = KBSyncManager(kb, config=cfg)
p = pathlib.Path("wqb_harness/kb/external/community.db")
n = mgr.import_sqlite_file(p)
print("IMPORTED", n)
print("STATS", kb.get_stats())
with kb._connect_fts() as c:
    rows = c.execute("select item_id, title, length(qa_summary) blen, vote_count, comment_count from community_items limit 3").fetchall()
    for r in rows: print("ROW", dict(r))