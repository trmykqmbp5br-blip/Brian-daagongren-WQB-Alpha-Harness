
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)

TARGETS = {
 "EUR": [("TOP800", d) for d in ("analyst69","analyst_consensus","fundamental23","fundamental17","model26","pv20","pv13","pv29","fundamental6","model38")],
 "GLB": [("TOPDIV3000", d) for d in ("analyst69","fundamental17","model110","pv13","model38","fundamental6")],
}
store = {}
for region, items in TARGETS.items():
    for uni, ds in items:
        try:
            fs = brain_api.get_datafields(http, region=region, delay=1, universe=uni, dataset_id=ds, data_type="MATRIX")
        except Exception as e:
            print("ERR", region, ds, str(e)[:70]); continue
        rows = [{"id": f["id"], "cov": round(f.get("coverage") or 0, 3), "u": f.get("userCount"),
                 "desc": (f.get("description") or "")[:90]}
                for f in fs if (f.get("coverage") or 0) >= 0.85]
        store[f"{region}/{ds}"] = rows
        print(f"{region}/{ds}: total={len(fs)} cov>=.85={len(rows)}")
json.dump(store, open("_fields_all.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
print("saved", sum(len(v) for v in store.values()))
