---
title: "How to use nan_mask operator"
type: forum_insight
permalink: memory/forum_insights/forum_35117915249303_how-to-use-nan_mask-operator
item_id: 35117915249303
votes: 0
tags: [forum, concentrated_weight]
---

# How to use nan_mask operator

## Observations
- [summary] Nan_mask is more like technical operator for filtering. It would be hard to find alpha using only this operator  as it reduces coverage by replacing some alpha weights with nan.

You should use in 2 cases:

To cut outliers by replacing extreme values to nan.

Something like nan_mask(alpha, 5-abs(group_zscore(alpha,market))). Here we replace values to nan if it alpha have more then 5 standard deviations far from average.

Inside aggregation operators.

Inside Time-series that can handle nan values.

Example: ts_mean(nan_mask(returns, returns), 5)

We find average returns, but only it is positive

Inside group_ operators.

alpha – group_min(nan_mask(alpha, rank(alpha)-0.05), group)

We subtract min value over group ignoring bottom 5% of alpha values
- [code_template] `group_zscore(alpha,market)))`
- [code_template] `ts_mean(nan_mask(returns, returns), 5)`
- [code_template] `group_min(nan_mask(alpha, rank(alpha)-0.05), group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
