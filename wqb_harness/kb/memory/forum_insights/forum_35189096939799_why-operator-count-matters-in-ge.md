---
title: "Why Operator Count Matters in Genius"
type: forum_insight
permalink: memory/forum_insights/forum_35189096939799_why-operator-count-matters-in-ge
item_id: 35189096939799
votes: 0
tags: [forum, general]
---

# Why Operator Count Matters in Genius

## Observations
- [summary] At first, I ignored “operator count,” thinking it was just a side metric. But in Genius competitions, it can decide tie-breaks.

Some tricks to increase operator count without changing logic:

Use
longer equivalents
(e.g.,
`ts_sum(x,d)/d`
instead of
`ts_mean`
).

Add
extra normalization
like
`zscore`
before ranking.

Small adjustments, but sometimes they’re exactly what you need to edge ahead in Genius rankings.
- [code_template] `ts_sum(x,d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
