---
title: "Boosting Operator Count for Genius Tie Breakers"
type: forum_insight
permalink: memory/forum_insights/forum_34493303973527_boosting-operator-count-for-geni
item_id: 34493303973527
votes: 0
tags: [forum, general]
---

# Boosting Operator Count for Genius Tie Breakers

## Observations
- [summary] In Genius, quarterly tiers often come down to tie breakers, and operator count is one of the six factors. A simple way to gain an edge is to replace shortcut operators with their longer, equivalent forms. This increases operator usage without actually changing the signal.

Here are some quick examples:

Operator

Equivalent Expression

`ts_mean(x, d)`

`ts_sum(x, d) / d`

`ts_zscore(x, d)`

`(x - ts_mean(x, d)) / ts_std_dev(x, d)`

`ts_max_diff(x, d)`

`x - ts_max(x, d)`

`ts_min_diff(x, d)`
- [code_template] `ts_mean(x, d)`
- [code_template] `ts_sum(x, d)`
- [code_template] `ts_zscore(x, d)`
- [code_template] `ts_mean(x, d)) / ts_std_dev(x, d)`
- [code_template] `ts_max_diff(x, d)`
- [code_template] `ts_max(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
