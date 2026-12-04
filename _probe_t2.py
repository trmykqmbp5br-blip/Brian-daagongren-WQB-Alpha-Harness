
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
def show(path, params=None, n=600):
    try:
        r = http.request("GET", path, params=params)
        j = r.json()
        print("==", path, r.status_code, json.dumps(j, ensure_ascii=False)[:n])
    except Exception as e:
        st = getattr(getattr(e, "response", None), "status_code", "?")
        print("ERR", path, st, type(e).__name__)
for p in ("/themes/list", "/powerpool/themes", "/users/self/themes", "/competitions/POWER_POOL",
          "/data-sets/themes", "/pyramids", "/users/self/pyramids", "/users/self/activities/base-payment",
          "/competitions?limit=20"):
    show(p)
