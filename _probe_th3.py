
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
r = http.request("GET", "/users/self/alphas", params={"limit":20,"offset":0,"status":"UNSUBMITTED","order":"-dateSubmitted"})
seen = {}
for a in r.json()["results"]:
    for c in ((a.get("is") or {}).get("checks") or []):
        if c.get("name") in ("MATCHES_THEMES","MATCHES_PYRAMID"):
            seen.setdefault(c["name"], []).append(c)
for k, v in seen.items():
    print("==", k, "n", len(v))
    print(json.dumps(v[0], ensure_ascii=False, indent=1)[:1500])
