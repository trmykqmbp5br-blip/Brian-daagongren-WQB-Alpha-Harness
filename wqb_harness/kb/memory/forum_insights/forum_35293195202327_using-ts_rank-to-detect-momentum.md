---
title: "Using ts_rank to Detect Momentum Reversals"
type: forum_insight
permalink: memory/forum_insights/forum_35293195202327_using-ts_rank-to-detect-momentum
item_id: 35293195202327
votes: 0
tags: [forum, low_sharpe]
---

# Using ts_rank to Detect Momentum Reversals

## Observations
- [summary] Instead of raw returns, computing
`ts_rank(price, N)`
can highlight overextended moves in both directions.
Combining it with
`ts_arg_min(volatility, M)`
helps identify recent calm periods before rebounds.
I’ve found this approach often improves OS Sharpe without overfitting short spikes.
- [code_template] `ts_rank(price, N)`
- [code_template] `ts_arg_min(volatility, M)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
