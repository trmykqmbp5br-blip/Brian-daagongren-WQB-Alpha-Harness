
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
def show(path, params=None, n=400):
    try:
        r = http.request("GET", path, params=params)
        j = r.json()
        print("==", path, r.status_code, json.dumps(j, ensure_ascii=False)[:n])
    except Exception as e:
        print("ERR", path, getattr(e, "response", None) and e.response.status_code, type(e).__name__, str(e)[:120])
for p in ("/pyramid-multipliers", "/competitions/PPAC202612", "/competitions/GAC2026/themes",
          "/users/self/alphas?limit=3&offset=0&status=UNSUBMITTED&order=-dateSubmitted",
          "/users/self/activities/submissions"):
    show(p)
