
import json
d = json.load(open("_fields_all.json", encoding="utf-8"))
def pick(key, pats, n=8):
    rows = d.get(key, [])
    print(f"== {key} ({len(rows)} usable)")
    for p in pats:
        hits = [r for r in rows if p in r["id"].lower()][:n]
        for r in hits:
            print(f"    {r['id']:58s} cov {r['cov']:.2f} u{r['u']} | {r['desc'][:60]}")
pick("EUR/fundamental23", ["net_income","tot_assets","aor","equity","sales","ebit","cash_flow","gp_","inv_"])
pick("EUR/model26", ["score","recommend","rvsn","surprise","eps"])
pick("EUR/analyst69", ["eps","roe","sales","ltg","price"])
pick("EUR/pv29", ["",""])
