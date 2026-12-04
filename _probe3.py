
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)

def show(path, params=None, n=800):
    try:
        r = http.request("GET", path, params=params)
        j = r.json() if r.content else None
        print("==", path, r.status_code)
        print(json.dumps(j, ensure_ascii=False)[:n] if not isinstance(j,(int,float,str)) else j)
        print("   headers:", {k:v for k,v in r.headers.items() if k.lower().startswith(("x-ratelimit","retry"))})
    except Exception as e:
        print("ERR", path, type(e).__name__, str(e)[:300])

show("/users/self/simulations", {"limit":3,"offset":0})
show("/users/self/activities")
show("/themes")
show("/data-sets", {"instrumentType":"EQUITY","region":"GLB","delay":1,"universe":"TOPDIV3000","limit":5,"offset":0})
