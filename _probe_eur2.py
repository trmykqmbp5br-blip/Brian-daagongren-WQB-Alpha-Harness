
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
def probe(region, uni, ds, n=12, mincov=0.85):
    try:
        fs = brain_api.get_datafields(http, region=region, delay=1, universe=uni, dataset_id=ds, data_type="MATRIX")
    except Exception as e:
        print("ERR", ds, str(e)[:80]); return []
    good = [f for f in fs if (f.get("coverage") or 0) >= mincov and str(f.get("type","")).upper()=="MATRIX"]
    good.sort(key=lambda x: (int(x.get("userCount") or 9999), -(x.get("coverage") or 0)))
    print(f"== {region}/{uni} {ds}: total={len(fs)} usable={len(good)}")
    for f in good[:n]:
        print("    ", f["id"], "cov", round(f.get("coverage"),3), "u", f.get("userCount"), "|", (f.get("description") or "")[:55])
    return [f["id"] for f in good[:n]]
for ds in ("fundamental23","fundamental28","model26","pv87","pv20","analyst_consensus"):
    probe("EUR","TOP800",ds)
