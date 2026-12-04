
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
try:
    act = brain_api.get_daily_simulation_activity(http)
    print("daily activity:", json.dumps(act, ensure_ascii=False)[:1200])
except Exception as e:
    print("ERR activity", type(e).__name__, str(e)[:300])

# multiprocessing concurrency probe: /users/self
r = http.request("GET", "/users/self")
j = r.json()
print("self keys:", list(j.keys())[:40])
for k in ("maxSimultaneousSimulations","maxSimulationConcurrency","simulationLimit","dailySimulations","remainingSimulations"):
    if k in j: print(" ", k, j[k])
