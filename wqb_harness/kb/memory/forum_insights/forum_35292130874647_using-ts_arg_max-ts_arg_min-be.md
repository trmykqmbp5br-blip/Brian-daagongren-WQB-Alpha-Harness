---
title: "Using ts_arg_max / ts_arg_min Beyond Prices"
type: forum_insight
permalink: memory/forum_insights/forum_35292130874647_using-ts_arg_max-ts_arg_min-be
item_id: 35292130874647
votes: 0
tags: [forum, general]
---

# Using ts_arg_max / ts_arg_min Beyond Prices

## Observations
- [summary] Most use
`ts_arg_max`
or
`ts_arg_min`
on prices, but applying them to
volatility, momentum, or earnings surprises
can reveal timing edges. For example, the time since peak volatility often predicts cyclical sector rebounds.
Combining
`ts_arg_min(volatility, N)`
with cross-sectional rank improves OS robustness.
- [code_template] `ts_arg_min(volatility, N)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
