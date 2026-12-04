
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
for cid in ("GAC2026","AQP202612","ARC2026"):
    try:
        r = http.request("GET", f"/competitions/{cid}")
        j = r.json()
        print("==", cid, r.status_code)
        print(json.dumps(j, ensure_ascii=False)[:2500])
    except Exception as e:
        print("ERR", cid, type(e).__name__, str(e)[:200])
