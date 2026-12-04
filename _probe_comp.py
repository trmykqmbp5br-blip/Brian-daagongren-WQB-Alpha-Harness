
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy

cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)

for path in ("/competitions", "/users/self/competitions", "/users/self/alphas?limit=5&offset=0"):
    try:
        r = http.request("GET", path)
        print("==", path, r.status_code)
        j = r.json()
        if isinstance(j, dict):
            if "results" in j:
                print("count", j.get("count"))
                for x in j["results"][:6]:
                    print("  ", json.dumps({k: x.get(k) for k in ("id","name","status","type","region","delay","universe","theme","difficulty") if k in x}, ensure_ascii=False)[:300])
            else:
                print(json.dumps(j, ensure_ascii=False)[:800])
        else:
            print(str(j)[:500])
    except Exception as e:
        print("ERR", path, type(e).__name__, str(e)[:200])
