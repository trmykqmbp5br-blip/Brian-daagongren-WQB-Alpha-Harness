---
title: "Three things I learned this week about Fitness, hidden reversal and prod correlation"
type: forum_insight
permalink: memory/forum_insights/forum_44557078934039_three-things-i-learned-this-week
item_id: 44557078934039
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# Three things I learned this week about Fitness, hidden reversal and prod correlation

## Observations
- [summary] Sharing a few things from my last few batches in case they save someone a few sims.

A quick rule for Fitness. Fitness = Sharpe × sqrt(Returns / max(Turnover, 12.5%)). Rearranged, Fitness reaches 1.0 when turnover ≤ Returns × Sharpe². Before trying to cut turnover, I now compute that number. If the gap is large, decay and trade_when usually won’t close it. In my tests they cut Sharpe faster than turnover, and Fitness went down.

ts_rank on fundamental/cap with a short window is often price reversal in disguise. Quarterly fundamentals stay flat between reports, so ts_rank(ts_backfill(x / cap, ...), 15) mostly moves with cap. It behaved like short-term reversal: weak in AMER and a bad 2021. Longer windows behave more like actual value.

A slow fundamental leg fixed Fitness but pushed prod correlation above 0.9. Adding a slow value leg to a fast reversal signal took Fitness from 0.88 to 1.2. The catch is that operating_income/cap is so widely used that prod correlation went to 0.925. I’m now testing less common slow legs (asset growth, net share issuance) to get the Fitness benefit without the crowding.
- [code_template] `ts_rank(ts_backfill(x / cap, ...), 15)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
