
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
def show(path, params=None, n=900):
    try:
        r = http.request("GET", path, params=params)
        print("==", path, params, r.status_code)
        returns = r.json()
        if isinstance(returns, dict) and "results" in returns:
            print("   count", returns.get("count"), "first:", json.dumps(returns["results"][:3], ensure_ascii=False)[:n])
        else:
            print("   ", json.dumps(returns, ensure_ascii=False)[:n])
    except Exception as e:
        st = getattr(getattr(e, "response", None), "status_code", "?")
        print("ERR", path, params, st)
# universes per region probe
for reg, uni in (("EUR","TOP800"),("EUR","TOP1200"),("EUR","TOP2500"),("GLB","TOPDIV3000"),("GLB","TOP3000"),("GLB","MINVOL1M")):
    show("/data-sets", {"instrumentType":"EQUITY","region":reg,"delay":1,"universe":uni,"limit":1})
