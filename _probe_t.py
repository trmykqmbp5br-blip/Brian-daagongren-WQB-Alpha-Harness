
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
r = http.request("GET", "/users/self/alphas", params={"limit":100,"offset":0,"status":"ACTIVE","order":"-dateSubmitted"})
themes = {}
for a in r.json()["results"]:
    for t in (a.get("themes") or []):
        themes[t.get("id")] = t.get("name")
    for c in (a.get("is",{}) or {}).get("checks", []) or []:
        if c.get("name") == "MATCHES_THEMES":
            for t in (c.get("themes") or []):
                themes[t.get("id")] = (t.get("name"), t.get("multiplier"))
print("THEMES SEEN:")
for k,v in themes.items(): print("  ", k, v)
# also pyramids
pyrs = {}
for a in r.json()["results"]:
    for p in (a.get("pyramids") or []):
        pyrs[p.get("name")] = p.get("multiplier")
    for c in (a.get("is",{}) or {}).get("checks", []) or []:
        if c.get("name") == "MATCHES_PYRAMID":
            for p in (c.get("pyramids") or []):
                pyrs[p.get("name")] = (p.get("multiplier"), c.get("effective"))
print("PYRAMIDS:")
for k,v in pyrs.items(): print("  ", k, v)
