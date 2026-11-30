---
title: "Combining two decent signals and getting something worse? Check coverage first"
type: forum_insight
permalink: memory/forum_insights/forum_43713917724823_combining-two-decent-signals-and
item_id: 43713917724823
votes: 0
tags: [forum, low_sharpe]
---

# Combining two decent signals and getting something worse? Check coverage first

## Observations
- [summary] Spent the last few days trying to build composites out of newer datasets on GLB and kept running into the same wall, so writing this down in case it saves someone some sims.

Setup was simple. I had one signal around Sharpe 1.0 from employee review data and another around 1.0 from earnings call sentiment. Different vendors, different data, so I figured adding them would land somewhere near 1.3–1.4. It came back at 1.05. Tried a few more pairs and got the same story every time.

Took me a while to see what was going on, and it was a mix of things.

First one is coverage. The review data only covers about half the universe and the call data a bit more. If you write
`group_rank(A) + group_rank(B)`
, any stock missing either field becomes NaN, so the composite only trades the overlap. I was basically throwing away half my names and then wondering why Sharpe didn't improve. What worked better was centering each leg and letting missing legs count as zero:

`add(group_rank(A, industry) - 0.5, group_rank(B, industry) - 0.5, filter=true)`

Small side note, I tried group_zscore instead of the centered rank and it was much worse. Those fields update monthly, so the daily changes are mostly zero, and the zscore blows up the few real moves into huge outliers. Ranks behaved fine.

Second thing, and honestly the bigger one, was that the signals weren't as independent as I thought. I checked the daily pnl correlation between them and it was up around 0.8, and around 0.7 against some price-based alphas I already had. Review data and price data shouldn't move together like that. My guess is they all share some style tilt (quality or low beta, something like that) that country/industry neutralization doesn't take out, and a good chunk of the Sharpe was coming from that shared tilt. That would a
- [code_template] `group_rank(A) + group_rank(B)`
- [code_template] `group_rank(A, industry) - 0.5, group_rank(B, industry) - 0.5, filter=true)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
