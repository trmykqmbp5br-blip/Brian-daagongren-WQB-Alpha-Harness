
import json
d = json.load(open("_fields_all.json", encoding="utf-8"))
def show(key, pats):
    rows = d.get(key, [])
    print(f"\n== {key} usable={len(rows)}")
    seen=set()
    for p in pats:
        for r in rows:
            if p in r["id"].lower() and r["id"] not in seen:
                seen.add(r["id"])
                print(f"   {r['id']:60s} cov{r['cov']:.2f} u{r['u']} | {r['desc'][:62]}")
show("EUR/fundamental23", ["fnd23_net_income","fnd23_tot_assets","fnd23_aor","fnd23_ebit","equity","sales","revenue","fnd23_capex","fnd23_assets","fnd23_liab"])
show("EUR/model26", ["arm_score","arm_recommendations","surprise_last","country_rank","global_percentile"])
show("EUR/pv20", ["beta_market_20d","adv60","neutret","page"])
show("EUR/model38", ["",""])
show("EUR/pv29", ["",""])
