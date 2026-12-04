
import json, re
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
r = http.request("GET", "/users/self/alphas", params={"limit":100,"offset":0,"status":"ACTIVE"})
res = r.json()["results"]
print("active:", len(res))
OPS = set()
rows=[]
for a in res:
    reg = (a.get("settings") or {}).get("region")
    expr = ((a.get("regular") or {}).get("code") or "")
    cls = [str((c or {}).get("id")) for c in (a.get("classifications") or [])]
    rows.append((a["id"], reg, (a.get("settings") or {}).get("delay"), cls, expr))
    for m in re.finditer(r"\b([a-z_][a-z0-9_]*)\s*\(", expr):
        OPS.add(m.group(1))
print("ops used:", sorted(OPS))
# field-like identifiers
FIELDS=set()
for _,_,_,_,expr in rows:
    for m in re.finditer(r"\b([a-z][a-z0-9_]{4,})\b(?!\s*\()", expr):
        t=m.group(1)
        if t in ("and","or","not","true","false"): continue
        FIELDS.add(t)
print("field-like tokens:", len(FIELDS))
print(sorted(FIELDS)[:80])
json.dump([{"id":r[0],"region":r[1],"delay":r[2],"cls":r[3],"expr":r[4]} for r in rows], open("_active_alphas.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
