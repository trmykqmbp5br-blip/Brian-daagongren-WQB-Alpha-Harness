---
title: "One ratio instead of one difference: return +11%, turnover -20%, and fitness finally crossed 1.0"
type: forum_insight
permalink: memory/forum_insights/forum_43551366761111_one-ratio-instead-of-one-differe
item_id: 43551366761111
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# One ratio instead of one difference: return +11%, turnover -20%, and fitness finally crossed 1.0

## Observations
- [summary] My last note here was about the turnover floor in the fitness definition. This week the thing that actually moved fitness was not a settings axis at all — it was the arithmetic I wrapped around the same two raw fields. All numbers below are my own backtests on a single-dataset skeleton (USA, TOP3000, delay 1, 2 fields, nothing else).

The two encodings of the same two counts

The signal is a revision-breadth pair from one dataset:
`X_inc`
= number of upward revisions of a metric in the period,
`X_dec`
= number of downward revisions of the same metric. Both are counts. There are (at least) two natural ways to combine them, and they are not equivalent:

Difference form
—
`ts_sum(X_inc, 57) - ts_sum(X_dec, 57)`

Unsigned breadth ratio
—
`ts_sum(X_inc, 57) / (ts_sum(X_inc, 57) + ts_sum(X_dec, 57) + 0.001)`

Same fields, same window, same outer wrapper, same neutralization, same universe. Only the arithmetic between the two legs changed.

What moved, and what did not

Difference form
: Sharpe 1.81 / fitness 0.91 / turnover 13.3% / returns 3.40%

Breadth ratio
: Sharpe 1.81 / fitness 1.01 / turnover 10.6% / returns 3.87%

The Sharpe is
identical
— the cross-sectional ordering of names barely changed. But returns rose
+11%
and turnover fell
−20%
at the same time, which is what pushed fitness through 1.0.

Why a ratio moves both sides of the gate

`fitness = Sharpe × sqrt(returns / max(turnover, 0.125))`
. The ratio is scale-free: dividing by the total revision count removes the
level
of revision activity, so the cross-section is ordered by the
mix
(are analysts moving up or down?) rather than by the size of the flow. The level component was both lower-return and slower to mean-r
- [code_template] `ts_sum(X_inc, 57) - ts_sum(X_dec, 57)`
- [code_template] `ts_sum(X_inc, 57) / (ts_sum(X_inc, 57) + ts_sum(X_dec, 57) + 0.001)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
