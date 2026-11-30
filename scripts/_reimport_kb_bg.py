import sys, pathlib; sys.path.insert(0, ".")
from wqb_harness.core.config import load_settings
from wqb_harness.core.kb_store import KBStore
from wqb_harness.core.kb_sync import KBSyncManager
cfg = load_settings()
kb = KBStore(config=cfg)
with kb._connect_fts() as c:
    c.execute("DELETE FROM community_items")
    c.execute("DELETE FROM community_fts")
mgr = KBSyncManager(kb, config=cfg)
n = mgr.import_sqlite_file(pathlib.Path("wqb_harness/kb/external/community.db"))
print("IMPORTED", n)
print("STATS", kb.get_stats())