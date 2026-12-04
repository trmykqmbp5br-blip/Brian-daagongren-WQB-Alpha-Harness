
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
ds = brain_api.get_datasets(http, region="EUR", delay=1, universe="TOP800")
cats = {}
for d in ds:
    c = d.get("category"); cid = (c or {}).get("id") if isinstance(c, dict) else c
    if cid in ("analyst","fundamental","model","pv"):
        cats.setdefault(cid, []).append(d)
for cid, rows in cats.items():
    rows.sort(key=lambda x: -int(x.get("fieldCount") or 0))
    print("==", cid, len(rows))
    for d in rows[:10]:
        print("   ", d.get("id"), "fields", d.get("fieldCount"), "alpha", d.get("alphaCount"), "users", d.get("userCount"))
