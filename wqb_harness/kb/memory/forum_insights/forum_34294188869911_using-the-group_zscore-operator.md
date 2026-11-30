---
title: "Using the group_zscore Operator with Grouped Data"
type: forum_insight
permalink: memory/forum_insights/forum_34294188869911_using-the-group_zscore-operator
item_id: 34294188869911
votes: 0
tags: [forum, general]
---

# Using the group_zscore Operator with Grouped Data

## Observations
- [summary] Although the Z-score is a powerful measure for standardizing data, and
`ts_zscore`
extends this concept to time series data, the idea can be further expanded to grouped data by using the
`group_zscore`
operator.

How
`group_zscore`
is calculated

The
`group_zscore`
operator computes the Z-score within a specific group. The formula for
`group_zscore`
is:

Where:

x
is the data,

group_mean(x,group)group\_mean(x, group)
g
ro
u
p
_
m
e
an
(
x
,
g
ro
u
p
- [code_template] `group_mean(x,group)group\_mean(x, group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
