---
title: "Use the group_zscore operator with grouped data."
type: forum_insight
permalink: memory/forum_insights/forum_34265329588375_use-the-group_zscore-operator-wi
item_id: 34265329588375
votes: 0
tags: [forum, general]
---

# Use the group_zscore operator with grouped data.

## Observations
- [summary] Although the Z-score is a powerful measure for standardizing data, and
`ts_zscore`
extends this concept to time-series data, it can be further extended to grouped data using the
`group_zscore`
operator.

How
`group_zscore`
is calculated

The
`group_zscore`
operator computes the Z-score within a specific group. Its formula is:

`group_zscore = (x - group_mean(x, group )) / group_stddev(x, group )`

Where:

`x`
is the data,

`group_mean(x, group)`
is the mean of
`x`
within the group,

`group_stddev(x, group)`
is the standard deviation of
`x`
within the group.

Thus,
`group_zscore`
is useful when you want to normalize data within specific subgroups.

Some application ideas
- [code_template] `group_mean(x, group )) / group_stddev(x, group )`
- [code_template] `group_mean(x, group)`
- [code_template] `group_stddev(x, group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
