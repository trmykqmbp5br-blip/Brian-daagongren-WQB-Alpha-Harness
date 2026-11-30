---
title: "LEARNING TIME:EXPONENTIAL MOVING AVERAGE {EMA} AS A TYPE OF MEAN"
type: forum_insight
permalink: memory/forum_insights/forum_30222778096023_learning-time-exponential-moving
item_id: 30222778096023
votes: 0
tags: [forum, concentrated_weight]
---

# LEARNING TIME:EXPONENTIAL MOVING AVERAGE {EMA} AS A TYPE OF MEAN

## Observations
- [summary] Exponential Moving Average (EMA) is commonly used as a smoothing function to calculate a mean that gives more weight to recent data points. This makes it different from a simple moving average (SMA), which assigns equal weight to all observations.

Implementation in BRAIN
;
The simplest implementation in BRAIN is by using the linear decay function.The linear decay function calculates a weighted moving average where recent values receive higher weight. An exponentially decreasing weight is applied to past values over the specified period.Below is the syntax:

ts_decay_linear
(
signal
,
period
)

Use case in Alphas;
1.Trend Following.
*Price above the EMA suggests an uptrend. If below ,a downtrend.Can be used with the
transformational operator
% trade_when(x,y,z) %
ot the
logical operator %
if_else(input1,input2,input3)
2.Price momentum & Mean Reversion
*A stock far above its  EMA might revert back to its mean price i.e
close-ts_decay_linear(close,20)
can indicate price momentum.
* inverse(divide(close,ts-decay_linear(close,20)))  OR
-1*(divide(close,ts-decay_linear(close,20)))
can identify overbought or oversold conditions.

3.Combining with other signals.
EMA can be used with volume, volatility, or fundamental factors.
Example:
ts_decay_linear
(
volume,20
)
/volume
can signal volume-based momentum.

HAPPY LEARNING!!
- [code_template] `trade_when(x,y,z)`
- [code_template] `if_else(input1,input2,input3)`
- [code_template] `ts_decay_linear(close,20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
