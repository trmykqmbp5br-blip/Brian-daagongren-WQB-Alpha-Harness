
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
themes = {}
pyrs = {}
for off in (0,100,200,300,400,500,600,700):
    try:
        r = http.request("GET", "/users/self/alphas", params={"limit":100,"offset":off,"status":"UNSUBMITTED","order":"-dateSubmitted"})
    except Exception as e:
        print("stop at", off, type(e).__name__); break
    res = r.json().get("results", [])
    if not res: break
    for a in res:
        for c in ((a.get("is") or {}).get("checks") or []):
            if c.get("name") == "MATCHES_THEMES":
                for t in (c.get("themes") or []):
                    themes.setdefault(t.get("name"), set()).add(t.get("multiplier"))
            if c.get("name") == "MATCHES_PYRAMID":
                for p in (c.get("pyramids") or []):
                    pyrs.setdefault(p.get("name"), set()).add(p.get("multiplier"))
print("LIVE THEMES (name -> multipliers seen):")
for k,v in sorted(themes.items()): print("  ", k, sorted(v))
print("PYRAMIDS seen:", len(pyrs))
for k,v in sorted(pyrs.items()): print("  ", k, sorted(v))
