
import json
p = "wqb_harness/data/sim_options_snapshot.json"
d = json.load(open(p, encoding="utf-8"))
print(type(d), list(d)[:20] if isinstance(d, dict) else len(d))
def walk(o, depth=0):
    if depth > 1: return
    if isinstance(o, dict):
        for k, v in list(o.items())[:12]:
            print("  "*depth, k, type(v).__name__, (str(v)[:120] if not isinstance(v,(dict,list)) else ""))
            walk(v, depth+1)
walk(d)
