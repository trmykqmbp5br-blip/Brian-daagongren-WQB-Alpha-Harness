---
title: "Region-Agnostic alphas, part 2: six problems that blocked my RAs (and the fixes that worked)"
type: forum_insight
permalink: memory/forum_insights/forum_44059122608791_region-agnostic-alphas-part-2
item_id: 44059122608791
votes: 0
tags: [forum, low_sharpe]
---

# Region-Agnostic alphas, part 2: six problems that blocked my RAs (and the fixes that worked)

## Observations
- [summary] A while ago I shared how I find Region-Agnostic (RA) alphas and how to fix the classic 6/8. Many of you asked for more, and since ARC2026 rewards RA alphas, here is part 2: the six problems that cost me the most time, and what finally worked.

1. Route whole regions, never single stocks

Your four children often need different blends. The obvious way is a stock-level switch, e.g. if_else(is_us_stock, blend_A, blend_B). In the GLB child this leaks: stocks from every region end up in every branch, and the EMEA or AMER sub-region check fails.

What works is choosing the blend
once per child
, from a number that is the same for every stock in that universe. Example: the share of stocks whose country uses a currency near or below the dollar.

`cm = group_median(ts_backfill(fnd17_1_usdtorepexrate,250),country);
lo = cm < 1.06;
fr = group_mean(lo,1,market);
if_else(fr > 0.97, usa_blend, if_else(fr < 0.25, asi_blend, eur_glb_blend))`

fr is about 1 in the USA child, under 0.25 in ASI, and in between for EUR and GLB. A second threshold (around 0.65) separates EUR from GLB if they need different blends.

2. Screen the full expression, not the branch

An RA child equals a single-region simulation of the
full
expression, bit for bit. A branch that scores 1.85 on its own can come out at 1.65 inside the routed expression. Always screen the complete expression in each region before you spend an RA parent, and read prod correlation on the USA screen early.

3. ASI robust-universe: the check that blocks most attempts

The robust check re-simulates on liquid ASI names and needs roughly 90% of your Sharpe there. Signals that live in small illiquid names fail it. What helped me:

A total-assets size floor, e.g. multiply(x, sz > 0.35, 0.2 + sz*1.6) with sz = group_rank(ts_backfill(fnd17_ata,380),country). Floors between 0.35 and 0.45 often decide pass or fail.

<
- [code_template] `if_else(is_us_stock, blend_A, blend_B)`
- [code_template] `group_median(ts_backfill(fnd17_1_usdtorepexrate,250),country)`
- [code_template] `group_mean(lo,1,market)`
- [code_template] `if_else(fr > 0.97, usa_blend, if_else(fr < 0.25, asi_blend, eur_glb_blend))`
- [code_template] `group_rank(ts_backfill(fnd17_ata,380),country)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
