
import json
from wqb_harness.core.config import load_settings
from wqb_harness.core.auth import create_session
from wqb_harness.core.http_client import BrainHttp, RetryPolicy
cfg = load_settings()
http = BrainHttp(lambda: create_session(cfg), policy=RetryPolicy(), cfg=cfg)
r = http.request("GET", "/users/self/alphas", params={"limit":100,"offset":0,"status":"UNSUBMITTED","order":"-dateSubmitted"})
r2 = http.request("GET", "/users/self/alphas", params={"limit":100,"offset":0,"status":"ACTIVE"})
print("unsubmitted sample settings:")
for a in r.json()["results"][:5]:
    s = a.get("settings", {})
    print("  ", a["id"], s.get("region"), s.get("universe"), "d", s.get("delay"), s.get("neutralization"), "decay", s.get("decay"), "trunc", s.get("truncation"))
j2 = r2.json()
print("ACTIVE count:", j2.get("count"))
from collections import Counter
c = Counter()
for a in j2["results"][:100]:
    s = a.get("settings", {})
    cls = a.get("classifications") or []
    ids = tuple(sorted(str((x or {}).get("id")) for x in cls))
    c[(s.get("region"), s.get("delay"), ids)] += 1
for k,v in c.most_common(15):
    print("  ", v, k)
print("sample active:", json.dumps(j2["results"][:1], ensure_ascii=False)[:1500])
