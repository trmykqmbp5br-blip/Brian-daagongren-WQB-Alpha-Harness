---
title: "Optimizing Turnover with a Combination of decay and signed_power Operators"
type: forum_insight
permalink: memory/forum_insights/forum_35244125274647_optimizing-turnover-with-a-combi
item_id: 35244125274647
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# Optimizing Turnover with a Combination of decay and signed_power Operators

## Observations
- [summary] The Problem of High Turnover
Excessive turnover not only lowers the Sharpe ratio but also reduces the practical viability of an Alpha due to higher transaction costs.

The Approach

ts_decay_linear(x, d):
smooths the signal, giving more weight to recent data.

signed_power(x, p):
reduces the impact of extreme fluctuations while preserving the signal’s direction.

Example:

`alpha = ts_decay_linear(signed_power(expression, 0.5), 5)`

The Rationale

signed_power (p < 1):
compresses amplitude, mitigating noise from extreme values.

decay:
slows down the pace of signal changes, preventing over-trading.
- [code_template] `ts_decay_linear(x, d)`
- [code_template] `signed_power(x, p)`
- [code_template] `ts_decay_linear(signed_power(expression, 0.5), 5)`
- [code_template] `signed_power (p < 1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
