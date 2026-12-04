
import json, time
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)

targets = ["analyst15","analyst10","fundamental6","model109","pv13","model38"]
out = {}
for ds in targets:
    try:
        fs = brain_api.get_datafields(http, region="DEU", delay=1, universe="TOP500", dataset_id=ds, data_type="MATRIX")
        good = [f for f in fs if (f.get("coverage") or 0) >= 0.6 and (f.get("userCount") or 0) < 3000]
        good.sort(key=lambda x: -(x.get("coverage") or 0))
        out[ds] = [(f["id"], round(f.get("coverage") or 0,3), (f.get("description") or "")[:60]) for f in good[:14]]
        print(f"== {ds}: total={len(fs)} usable={len(good)}")
        for r in out[ds][:12]:
            print("   ", r[0], "cov", r[1], "|", r[2])
    except Exception as e:
        print("ERR", ds, type(e).__name__, str(e)[:120])
json.dump(out, open("_deu_fields.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
