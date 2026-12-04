
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
r = http.request("GET", "/users/self/alphas", params={"limit":100,"offset":0,"order":"-dateSubmitted"})
res = r.json()["results"]
picked = {}
for a in res:
    reg = (a.get("settings") or {}).get("region")
    if reg in ("EUR","GLB") and reg not in picked:
        picked[reg] = a["id"]
print("picked", picked)
for reg, aid in picked.items():
    d = http.request("GET", f"/alphas/{aid}").json()
    print("==", reg, aid, "status", d.get("status"), "grade", d.get("grade"))
    for c in ((d.get("is") or {}).get("checks") or []):
        if c.get("name") in ("MATCHES_THEMES","MATCHES_PYRAMID","MATCHES_COMPETITION"):
            print("   ", json.dumps(c, ensure_ascii=False)[:700])
