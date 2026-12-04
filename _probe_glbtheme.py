
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
themes = {}
checked = 0
for off in (0, 100, 200):
    r = http.request("GET", "/users/self/alphas", params={"limit":100,"offset":off,"status":"UNSUBMITTED","order":"-dateSubmitted"})
    for a in r.json().get("results", []):
        s = a.get("settings") or {}
        if s.get("region") != "GLB":
            continue
        checked += 1
        for c in ((a.get("is") or {}).get("checks") or []):
            if c.get("name") == "MATCHES_THEMES":
                for t in (c.get("themes") or []):
                    themes[t.get("id")] = (t.get("name"), t.get("multiplier"))
    print("offset", off, "glb seen", checked)
print("GLB THEMES:", json.dumps(themes, ensure_ascii=False, indent=1))
