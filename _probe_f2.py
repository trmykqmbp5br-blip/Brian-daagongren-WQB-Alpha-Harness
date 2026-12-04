
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)

targets = [
  ("analyst","analyst69"), ("analyst","analyst15"), ("analyst","analyst_consensus"),
  ("fundamental","fundamental6"), ("fundamental","fundamental28"),
  ("model","predictive_starmine"), ("model","model110"), ("model","model109"),
  ("pv","pv13"), ("pv","pv37"),
]
for cat, ds in targets:
    try:
        fs = brain_api.get_datafields(http, region="USA", delay=1, universe="TOP3000", dataset_id=ds, data_type="MATRIX")
        good = [f for f in fs if (f.get("coverage") or 0) > 0.5]
        print(f"== {cat}/{ds}: total={len(fs)} cov>0.5={len(good)}")
        for f in sorted(good, key=lambda x: -(x.get("coverage") or 0))[:8]:
            print("    ", f.get("id"), "| cov", round(f.get("coverage") or 0,3), "|", (f.get("description") or "")[:70])
    except Exception as e:
        print("ERR", ds, type(e).__name__, str(e)[:150])
