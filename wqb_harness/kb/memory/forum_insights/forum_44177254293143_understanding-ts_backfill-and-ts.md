---
title: "UNDERSTANDING ts_backfill AND ts_rank OPERATORS"
type: forum_insight
permalink: memory/forum_insights/forum_44177254293143_understanding-ts_backfill-and-ts
item_id: 44177254293143
votes: 0
tags: [forum, general]
---

# UNDERSTANDING ts_backfill AND ts_rank OPERATORS

## Observations
- [summary] `ts_backfill(x, d)`
: The Coverage Optimizer

This operator carries the last known valid value of a dataset forward for
`d`
days to replace missing data (NaNs).

How it works:
If a stock reports a fundamental metric on Monday, but reports nothing on Tuesday or Wednesday, the raw dataset will show NaNs for those days.
`ts_backfill(x, 10)`
will copy Monday's value into Tuesday and Wednesday, up to a maximum of 10 days, until a new value is published.

Best Use Case:
Infrequently updated datasets. Fundamental data (assets, debt) usually updates quarterly, and news or insider trading data (
`insd1_gvkey`
) is sporadic. As noted in standard robustness practices, applying an operator like
`ts_backfill(news_prev_close, 60)`
can instantly increase a dataset's coverage from 33% to almost 100%

Warning:
Do not use
`ts_backfill`
on highly fluid daily data like price or volume. Stagnant daily prices will break your alpha.
- [code_template] `ts_backfill(x, d)`
- [code_template] `ts_backfill(x, 10)`
- [code_template] `ts_backfill(news_prev_close, 60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
