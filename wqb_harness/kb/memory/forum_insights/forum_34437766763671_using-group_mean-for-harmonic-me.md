---
title: "Using group_mean for Harmonic Mean"
type: forum_insight
permalink: memory/forum_insights/forum_34437766763671_using-group_mean-for-harmonic-me
item_id: 34437766763671
votes: 0
tags: [forum, concentrated_weight]
---

# Using group_mean for Harmonic Mean

## Observations
- [summary] The operator
`group_mean(datafield, weight, group)`
replaces all elements in a group with the weighted mean of the chosen datafield.

One useful application is calculating the
harmonic mean
of ratios. Harmonic means are often better than arithmetic means for ratios like P/E or P/B because they reduce the impact of extreme values.

Examples:

Industry P/E ratio
(harmonic mean):

`1 / ( group_mean (eps / close, 1 , industry))`

Industry P/B ratio
(harmonic mean):
- [code_template] `group_mean(datafield, weight, group)`
- [code_template] `group_mean (eps / close, 1 , industry))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
