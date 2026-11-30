---
title: "Simple Time-Series Ranking Example"
type: forum_insight
permalink: memory/forum_insights/forum_37607089117079_simple-time-series-ranking-examp
item_id: 37607089117079
votes: 0
tags: [forum, general]
---

# Simple Time-Series Ranking Example

## Observations
- [summary] The function
`ts_rank(x, d, constant = 0)`
computes the normalized rank of the current value of
`x`
within its own time series over the past
`d`
days. The ranking is performed only across the historical values of the same instrument (not cross-sectionally), and the output lies between 0 and 1. The first element of the input series is always treated as the most recent value.

For example, consider
`x = (100, 0, 200)`
with
`d = 3`
, where the values are ordered from latest to oldest. Over this window, the sorted values are
`{0, 100, 200}`
. Since the current value is
`100`
, which lies in the middle of the distribution, its normalized rank is
`0.5`
. Therefore, the output of
`ts_rank(x, 3)`
is
`0.5`
- [code_template] `ts_rank(x, d, constant = 0)`
- [code_template] `ts_rank(x, 3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
