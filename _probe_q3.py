
from datetime import date, timedelta
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
since = (date.today() - timedelta(days=6)).isoformat()
print("today:", date.today().isoformat())
print(brain_api.get_daily_simulation_activity(http, start_date=since))
r = http.request("GET", "/users/self/activities/submissions")
import json; print("subs:", json.dumps(r.json().get("current"), ensure_ascii=False))
