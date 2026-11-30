---
title: "[Tip] Optimize turnover using decay and signed_power()"
type: forum_insight
permalink: memory/forum_insights/forum_36931050226327_-tip-optimize-turnover-using-de
item_id: 36931050226327
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# [Tip] Optimize turnover using decay and signed_power()

## Observations
- [summary] Excessive turnover not only reduces the Sharpe ratio but also makes an Alpha difficult to execute in real trading because transaction costs rise significantly. To address this, we can apply two techniques:
ts_decay_linear(x, d)
, which smooths the signal by giving greater weight to recent data, and
signed_power(x, p)
, which reduces the influence of extreme fluctuations while preserving the signal’s direction. For example:
`alpha = ts_decay_linear(signed_power(expression, 0.5), 5)`
This combination works well because
signed_power
with
p < 1
compresses amplitude and limits noise from extreme values, while
decay
slows down signal changes and prevents unnecessary trading. As a result, using both together helps the Alpha respond more reasonably—maintaining its directional intent while lowering trading costs.

Question:
What effect would you expect if the decay window were increased from 5 to 10 or 20?
- [code_template] `ts_decay_linear(x, d)`
- [code_template] `signed_power(x, p)`
- [code_template] `ts_decay_linear(signed_power(expression, 0.5), 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
