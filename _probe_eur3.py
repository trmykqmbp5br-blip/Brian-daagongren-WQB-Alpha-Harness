
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
from wqb_harness.core import brain_api
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
store = json.load(open("_fields_all.json", encoding="utf-8"))
for ds in ("analyst7","analyst4","analyst16","pv37","pv173","continuation_score","model25","fundamental72","fundamental45","pv30"):
    try:
        fs = brain_api.get_datafields(http, region="EUR", delay=1, universe="TOP800", dataset_id=ds, data_type="MATRIX")
    except Exception as e:
        print("ERR", ds, str(e)[:60]); continue
    rows=[{"id":f["id"],"cov":round(f.get("coverage") or 0,3),"u":f.get("userCount"),"desc":(f.get("description") or "")[:90]}
          for f in fs if (f.get("coverage") or 0)>=0.85]
    rows.sort(key=lambda r:(r["u"] if r["u"] is not None else 9999, -r["cov"]))
    store[f"EUR/{ds}"]=rows
    print(f"== EUR/{ds}: total={len(fs)} usable={len(rows)}")
    for r in rows[:6]: print("   ", r["id"], r["cov"], "u", r["u"], "|", r["desc"][:50])
json.dump(store, open("_fields_all.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
