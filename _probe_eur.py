
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
out={}
for ds in ("analyst69","fundamental17","model110","pv13","model109","fundamental6"):
    try:
        fs = brain_api.get_datafields(http, region="EUR", delay=1, universe="TOP800", dataset_id=ds, data_type="MATRIX")
        good=[f for f in fs if (f.get("coverage") or 0)>=0.75]
        good.sort(key=lambda x: ((x.get("userCount") or 9999), -(x.get("coverage") or 0)))
        out[ds]=[(f["id"], round(f.get("coverage"),3), f.get("userCount"), (f.get("description") or "")[:50]) for f in good]
        print(f"== {ds} total={len(fs)} cov>=.75={len(good)}")
        for r in out[ds][:12]: print("   ", r[0], r[1], "u", r[2], "|", r[3])
    except Exception as e:
        print("ERR", ds, type(e).__name__, str(e)[:100])
json.dump(out, open("_eur_fields.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
