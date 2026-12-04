
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
for region, uni in (("ASI","MINVOL1M"),("ASI","TOP600")):
    ds = brain_api.get_datasets(http, region=region, delay=1, universe=uni)
    print("==", region, uni, len(ds))
    for d in ds:
        c=d.get("category"); cid=(c or {}).get("id") if isinstance(c,dict) else c
        if cid in ("news","sentiment","socialmedia","model"):
            print("   ", d.get("id"), cid, "f", d.get("fieldCount"), "a", d.get("alphaCount"), "u", d.get("userCount"))
