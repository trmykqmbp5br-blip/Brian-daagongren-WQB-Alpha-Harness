---
title: "Using ts_rank and multiply operator"
type: forum_insight
permalink: memory/forum_insights/forum_39094448085143_using-ts_rank-and-multiply-opera
item_id: 39094448085143
votes: 0
tags: [forum, general]
---

# Using ts_rank and multiply operator

## Observations
- [summary] ts_rank
operator measures how the current value of a variable compares to its past values over a lookback period of d days. It assigns a normalized rank between 0 and 1 where higher values indicate relatively higher positions in the historical window. It is time-series based not across different assets.

syntax
ts_rank(x, d) x is the datafield while d is the lookback days

Multiply Operator computes the element-wise product of two or more inputs. It works with both scalars and time series data, combining them multiplicatively. By default, if any input is NaN, the result will also be NaN.

When filter = true, NaN values are treated as 1 so they do not affect the result.

Syntax multiply(x,y ...filter=false)
- [code_template] `ts_rank(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
