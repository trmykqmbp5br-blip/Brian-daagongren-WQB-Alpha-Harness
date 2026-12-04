
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
out={}
for ds in ("fundamental6","analyst69","model110","pv13","fundamental17"):
    try:
        fs = brain_api.get_datafields(http, region="GLB", delay=1, universe="TOPDIV3000", dataset_id=ds, data_type="MATRIX")
        good=[f for f in fs if (f.get("coverage") or 0)>=0.7]
        good.sort(key=lambda x: -(x.get("coverage") or 0))
        out[ds]=[(f["id"], round(f.get("coverage"),3), (f.get("description") or "")[:55]) for f in good[:10]]
        print(f"== {ds} total={len(fs)} cov>=.7={len(good)}")
        for r in out[ds][:8]: print("   ", r[0], r[1], "|", r[2])
    except Exception as e:
        print("ERR", ds, type(e).__name__, str(e)[:100])
json.dump(out, open("_glb_fields.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
