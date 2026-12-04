
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
def tryp(path, params):
    try:
        r = http.request("GET", path, params=params)
        j = r.json()
        n = j.get("count") if isinstance(j, dict) else None
        print("OK ", path, params, "count", n)
        return j
    except Exception as e:
        print("ERR", path, params, getattr(getattr(e,'response',None),'status_code','?'))
        return None
# Correct theme filter discovery
tryp("/data-sets", {"instrumentType":"EQUITY","region":"GLB","delay":1,"universe":"TOP3000","theme":True,"limit":5})
tryp("/data-fields", {"instrumentType":"EQUITY","region":"GLB","delay":1,"universe":"TOP3000","theme":True,"limit":5})
tryp("/data-sets", {"instrumentType":"EQUITY","region":"GLB","delay":1,"universe":"TOP3000","limit":5,"coverage":0.9})
# OPTIONS allowed params
try:
    r = http.request("OPTIONS", "/data-sets")
    print("OPTIONS /data-sets:", json.dumps(r.json(), ensure_ascii=False)[:1200])
except Exception as e:
    print("ERR OPTIONS", type(e).__name__)
