---
title: "Tutorial for Beginners: trade_when(x, y, z) in Transformational Operators"
type: forum_insight
permalink: memory/forum_insights/forum_32788197938199_tutorial-for-beginners-trade_wh
item_id: 32788197938199
votes: 0
tags: [forum, general]
---

# Tutorial for Beginners: trade_when(x, y, z) in Transformational Operators

## Observations
- [summary] The
`trade_when(x, y, z)`
operator is like a combination of a
switch + fuse
:

Switch (x)
: Generates signals based on your rules (y) when conditions are met.

Fuse (z)
: Forces liquidation (turns to NaN) when dangerous conditions occur.

Other cases
: Maintains the previous signal (reduces frequent trading).

Parameter Breakdown

This operator has three parameters, which can be understood as three questions:

x (Trigger condition for trading)
Question:
When should the trading signal be updated?
Example:

`volume >= ts_sum(volume, 5)/5`
(Act when trading volume surges beyond the 5-day average).

y (New Alpha signal)
Question:
What new strategy should be used if trading is triggered?
Example:

`rank(-returns)`
(Short stocks that have risen sharply recently).

z (Exit condition)
Que
- [code_template] `trade_when(x, y, z)`
- [code_template] `ts_sum(volume, 5)`
- [code_template] `rank(-returns)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
