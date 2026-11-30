---
title: "Getting Started on WorldQuant BRAIN: A Beginner’s Guide to Building Your First Alpha"
type: forum_insight
permalink: memory/forum_insights/forum_40952218098199_getting-started-on-worldquant-br
item_id: 40952218098199
votes: 0
tags: [forum, general]
---

# Getting Started on WorldQuant BRAIN: A Beginner’s Guide to Building Your First Alpha

## Observations
- [summary] 1. Describe one specific Alpha you created on Brain

I created the following alpha:

`rank(-ts_sum(group_mean(returns, volume, sector), 22)) * rank(-ts_delta(ts_decay_linear(close, 5), 1))`

2. What was the underlying idea or logic?

The alpha combines
sector-relative return behavior
and
short-term price reversal

The first component measures the cumulative sector-adjusted returns over the past 22 trading days. By applying a negative sign, the alpha favors stocks whose sector-relative performance has been weak, anticipating mean reversion.

The second component captures recent changes in a smoothed p
- [code_template] `rank(-ts_sum(group_mean(returns, volume, sector), 22)) * rank(-ts_delta(ts_decay_linear(close, 5), 1))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
