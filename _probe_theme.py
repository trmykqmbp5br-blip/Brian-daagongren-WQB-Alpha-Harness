
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)

# 1) theme datasets
for region, uni in (("GLB","TOPDIV3000"), ("USA","TOP3000"), ("EUR","TOP2500"), ("DEU","TOP500")):
    try:
        r = http.request("GET", "/data-sets", params={"instrumentType":"EQUITY","region":region,"delay":1,"universe":uni,"limit":100,"theme":"true"})
        j = r.json() or {}
        res = j.get("results") or []
        print("== theme datasets", region, uni, "count", j.get("count"), "len", len(res))
        cats = {}
        for d in res:
            c = d.get("category"); cid = c.get("id") if isinstance(c,dict) else c
            cats[cid] = cats.get(cid,0)+1
        print("   cats:", cats)
        for d in res[:80]:
            c = d.get("category"); cid = c.get("id") if isinstance(c,dict) else c
            print("    ", d.get("id"), cid, "fields", d.get("fieldCount"), "alpha", d.get("alphaCount"))
    except Exception as e:
        print("ERR", region, type(e).__name__, str(e)[:300])
