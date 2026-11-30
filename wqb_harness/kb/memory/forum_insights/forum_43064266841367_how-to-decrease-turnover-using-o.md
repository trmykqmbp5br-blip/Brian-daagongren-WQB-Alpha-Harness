---
title: "How to decrease turnover using operators"
type: forum_insight
permalink: memory/forum_insights/forum_43064266841367_how-to-decrease-turnover-using-o
item_id: 43064266841367
votes: 0
tags: [forum, high_turnover]
---

# How to decrease turnover using operators

## Observations
- [summary] Turnover directly impacts Alpha execution costs and performance on WorldQuant BRAIN. You can control how much your positions change over time using direct turnover and position-limiting operators:

*
hump(x, hump=0.01)
: Limits small signal changes. Increasing the hump value reduces turnover by filtering out noise, while reducing or removing it allows signals to move more freely, increasing turnover.

*
ts_decay_linear(x, d, dense=false)
: Reduces the impact of older signals by linearly smoothing positions. Using longer decay windows (d) decreases turnover, while shorter decay windows increase turnover.

*
ts_decay_exp_window(x, d, factor=f)
: Applies exponential decay to smooth positions. A larger factor reduces turnover, whereas a smaller factor creates a faster response and higher turnover.

*
ts_delta_limit(x, y, limit_volume=0.1)
: Restricts position changes relative to volume. Lowering limit_volume caps maximum position shifts to reduce turnover; increasing it allows bigger moves and higher turnover.

*
trade_when(x, y, z):
Executes trades only when specific conditions are met. Tightening conditions lowers turnover by filtering out weak trades, while loosening conditions increases turnover.

`Which operator do you rely on most for turnover tuning?`
- [code_template] `hump(x, hump=0.01)`
- [code_template] `ts_decay_linear(x, d, dense=false)`
- [code_template] `ts_decay_exp_window(x, d, factor=f)`
- [code_template] `ts_delta_limit(x, y, limit_volume=0.1)`
- [code_template] `trade_when(x, y, z)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
