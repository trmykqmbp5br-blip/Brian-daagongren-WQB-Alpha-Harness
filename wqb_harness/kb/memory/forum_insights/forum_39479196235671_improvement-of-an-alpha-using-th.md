---
title: "Improvement of an alpha using the decay operator on an Analyst Net Income Signal."
type: forum_insight
permalink: memory/forum_insights/forum_39479196235671_improvement-of-an-alpha-using-th
item_id: 39479196235671
votes: 0
tags: [forum, concentrated_weight]
---

# Improvement of an alpha using the decay operator on an Analyst Net Income Signal.

## Observations
- [summary] Alpha = ts_decay_linear(anl4_adjusted_netincome_ft, 5)

The logic behind this is that current updates in analysts' forward net income expectations contain valuable information about future stock performance. Applying the decay function gives more weight to the recent information while gradually reducing the effect of the historical data. This yields good results since the alpha reacts faster to the new information.
- [code_template] `ts_decay_linear(anl4_adjusted_netincome_ft, 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
