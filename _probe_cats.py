
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
from collections import defaultdict
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
CATS = ("analyst","fundamental","model","pv")
for region, uni in (("DEU","TOP500"),("EUR","TOP2500"),("USA","TOP3000")):
    try:
        ds = brain_api.get_datasets(http, region=region, delay=1, universe=uni)
        agg = defaultdict(lambda: [0,0,0])
        rows=[]
        for d in ds:
            c = d.get("category"); cid = (c or {}).get("id") if isinstance(c,dict) else c
            if cid in CATS:
                agg[cid][0]+=1
                agg[cid][1]+= int(d.get("fieldCount") or 0)
                agg[cid][2]+= int(d.get("alphaCount") or 0)
                rows.append((cid, d.get("id"), d.get("fieldCount"), d.get("alphaCount"), d.get("userCount")))
        print("==", region, uni, "total ds", len(ds))
        for k in CATS:
            print(f"   {k:12s} datasets={agg[k][0]:3d} fields={agg[k][1]:6d} alphas={agg[k][2]:6d}")
        print("   sample:", rows[:4])
    except Exception as e:
        print("ERR", region, type(e).__name__, str(e)[:200])
