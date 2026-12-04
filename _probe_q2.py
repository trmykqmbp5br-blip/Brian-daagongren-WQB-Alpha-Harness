
from datetime import date
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
today = date.today().isoformat()
try:
    act = brain_api.get_daily_simulation_activity(http, start_date="2026-11-25")
    print("daily sims:", act)
except Exception as e:
    print("ERR", type(e).__name__, str(e)[:200])
# try OPTIONS /simulations for quota info
try:
    r = http.request("OPTIONS", "/simulations")
    print("OPTIONS status", r.status_code, {k:v for k,v in r.headers.items() if 'ratelimit' in k.lower()})
except Exception as e:
    print("ERR OPTIONS", type(e).__name__, str(e)[:200])
