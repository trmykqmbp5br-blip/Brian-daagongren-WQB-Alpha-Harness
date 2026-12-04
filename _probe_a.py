
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
for aid in ("RR5bOZVa",):
    r = http.request("GET", f"/alphas/{aid}")
    j = r.json()
    print("keys:", list(j.keys()))
    print("themes:", json.dumps(j.get("themes"), ensure_ascii=False))
    print("classifications:", json.dumps(j.get("classifications"), ensure_ascii=False))
    isb = j.get("is") or {}
    print("is keys:", list(isb.keys()))
    print("checks:", json.dumps(isb.get("checks"), ensure_ascii=False)[:1500])
    print("sharpe", isb.get("sharpe"), "fitness", isb.get("fitness"), "turnover", isb.get("turnover"), "margin", isb.get("margin"))
