
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
# find EUR and GLB active alphas, print MATCHES_THEMES result
for reg in ("EUR","GLB"):
    r = http.request("GET", "/users/self/alphas", params={"limit":100,"offset":0,"status":"ACTIVE"})
    eur = [a for a in r.json()["results"] if (a.get("settings") or {}).get("region")==reg]
    print(reg, "active found in first 100:", len(eur))
# full scan only URLs we can afford: check the ones we know
for aid in ("RR5bOZVa",):
    pass
# print EUR theme conditions via a real EUR alpha if exists
r = http.request("GET", "/users/self/alphas", params={"limit":100,"offset":0,"order":"-dateSubmitted"})
import collections
regions = collections.Counter((a.get("settings") or {}).get("region") for a in r.json()["results"])
print("regions in latest 100:", regions)
