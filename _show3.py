
import json
d = json.load(open("_fields_all.json", encoding="utf-8"))
for key in ("EUR/pv29","EUR/model38","GLB/model38","GLB/fundamental17","GLB/analyst69"):
    rows = d.get(key, [])
    print(f"\n== {key} usable={len(rows)}")
    for r in rows[:25]:
        print(f"   {r['id']:62s} cov{r['cov']:.2f} u{r['u']} | {r['desc'][:55]}")
