---
title: "BUILDING ALPHAS FROM SCRATCH IN A SIMPLE WAY."
type: forum_insight
permalink: memory/forum_insights/forum_42266891800599_building-alphas-from-scratch-in
item_id: 42266891800599
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# BUILDING ALPHAS FROM SCRATCH IN A SIMPLE WAY.

## Observations
- [summary] In general an alpha is matching operators and data fields to give a meaning full message in fast expression langue given a specific region.

To start with identify the region say for example GLB , in GLB identify its most preforming region, second pick a data set considering your idea, knowing bosting operators like time series , try combining them with a single data set say  * ts_rank(x,25) * x being your identified data, mostly this might give correlation, next add, multiply etc. with a second field say * ts_rank(x,25)+(x) to see if your signal is performing , and there might be possibilities of weight or high turnover, with weight involve operators like ;ts_backfill,group_backfill,,,,,etc. and in case of turnover try to adjust decay slightly high or instead again use weight reducing operators. by this you could have come with different ideas by using different operators and data fields.

Leave a comment for detailed ways too or questions to be answered in the next post.
- [code_template] `ts_rank(x,25) * x being your identified data, mostly this might give correlation, next add, multiply etc. with a second field say * ts_rank(x,25)+(x)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
