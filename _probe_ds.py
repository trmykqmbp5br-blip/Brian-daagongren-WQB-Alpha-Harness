
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api

cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)

for region, uni in (("GLB","TOP3000"), ("GLB","TOPDIV3000"), ("USA","TOP3000")):
    try:
        ds = brain_api.get_datasets(http, region=region, delay=1, universe=uni)
        print("==", region, uni, "datasets:", len(ds))
        # summarize by category
        from collections import defaultdict
        cats = defaultdict(int)
        for d in ds:
            cat = d.get("category")
            cid = (cat or {}).get("id") if isinstance(cat, dict) else cat
            cats[cid] += 1
        print("  categories:", dict(cats))
        if region=="GLB" and uni=="TOPDIV3000":
            for d in ds:
                cat = d.get("category")
                cid = (cat or {}).get("id") if isinstance(cat, dict) else cat
                if cid in ("analyst","fundamental","model","pv"):
                    print("   ", d.get("id"), "|", cid, "| fields", d.get("fieldCount"), "| alphas", d.get("alphaCount"), "| users", d.get("userCount"))
    except Exception as e:
        print("ERR", region, uni, type(e).__name__, e)
