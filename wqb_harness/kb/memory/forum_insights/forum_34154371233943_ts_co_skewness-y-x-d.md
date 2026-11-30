---
title: "ts_co_skewness(y, x, d)"
type: forum_insight
permalink: memory/forum_insights/forum_34154371233943_ts_co_skewness-y-x-d
item_id: 34154371233943
votes: 0
tags: [forum, concentrated_weight]
---

# ts_co_skewness(y, x, d)

## Observations
- [summary] `ts_co_skewness(y, x, d)`

`ts_co_skewness`
computes the
third standardized cross central moment
, also known as
coskewness
, over the past
`d`
days.
While correlation captures linear co-movement, coskewness goes deeper—it shows
how two time series share asymmetry in their distributions

Why It’s Useful in Alpha Design:

Asymmetry Insight
– Detect if one variable tends to be high when the other experiences extreme positive or negative moves.

Risk-Aware Portfolio Building
– Adjust weights based on asymmetric dependencies between assets.

Advanced Factor Modeling
– Go beyond variance and covariance for richer multi-asset relationships.

Example:

`ts_co_skewness( return , volume, 90 )`
- [code_template] `ts_co_skewness(y, x, d)`
- [code_template] `ts_co_skewness( return , volume, 90 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
