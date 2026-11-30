---
title: "Difference Between rank, ts_rank, and rank_by_side"
type: forum_insight
permalink: memory/forum_insights/forum_35292460762007_difference-between-rank-ts_rank
item_id: 35292460762007
votes: 0
tags: [forum, general]
---

# Difference Between rank, ts_rank, and rank_by_side

## Observations
- [summary] In alpha research, understanding how different ranking operators behave is crucial for constructing effective signals.

`rank`

Computes the cross-sectional rank of a variable across all stocks at a given timestamp.

Useful when you want to compare stocks relative to each other
at the same point in time

Example:
`rank(pe_ratio)`
ranks all stocks by their P/E ratio today.

`ts_rank`

Computes the time-series rank of a variable
for each stock individually
over a rolling window.

Captures relative behavior of a stock
over time
, instead of comparing it to other stocks.

Example:
`ts_rank(close_price, 252)`
ranks today’s price against the past 252 days for that stock.
- [code_template] `rank(pe_ratio)`
- [code_template] `ts_rank(close_price, 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
