---
title: "How to increase and decrease turnover using operators"
type: forum_insight
permalink: memory/forum_insights/forum_39279174631703_how-to-increase-and-decrease-tur
item_id: 39279174631703
votes: 0
tags: [forum, high_turnover]
---

# How to increase and decrease turnover using operators

## Observations
- [summary] Direct Turnover / Position-Limiting Operators

These operators control
how much positions change over time
, so they can increase or decrease turnover depending on your settings:

hump(x, hump=0.01)
→ Currently
limits
changes in the signal. To increase turnover, you could
reduce its effect
(use a higher hump value or remove it) so signals move more freely.

ts_decay_linear(x, d, dense=false)
→ Linear decay reduces the impact of older signals, smoothing positions. Using
shorter decay windows
increases turnover because new information has more effect.

ts_decay_exp_window(x, d, factor=f)
→ Exponential decay; smaller factor = faster response = higher turnover.

ts_delta_limit(x, y, limit_volume=0.1)
→ Restricts change in position relative to some volume. Increasing limit_volume allows bigger moves → higher turnover.

trade_when(x, y, z)
→ Only executes trades when a condition is met. Loosening conditions (or removing unnecessary filters) increases turnover.
- [code_template] `hump(x, hump=0.01)`
- [code_template] `ts_decay_linear(x, d, dense=false)`
- [code_template] `ts_decay_exp_window(x, d, factor=f)`
- [code_template] `ts_delta_limit(x, y, limit_volume=0.1)`
- [code_template] `trade_when(x, y, z)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
