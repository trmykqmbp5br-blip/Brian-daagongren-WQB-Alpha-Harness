---
title: "Finding the Right Balance Between group_rank and group_zscore"
type: forum_insight
permalink: memory/forum_insights/forum_34337306217367_finding-the-right-balance-betwee
item_id: 34337306217367
votes: 0
tags: [forum, general]
---

# Finding the Right Balance Between group_rank and group_zscore

## Observations
- [summary] Hi. I’ve been exploring different ways to handle cross-sectional normalization, and I’m a bit curious about how others approach it.

group_rank(x, group)
is nice because it makes signals more robust and less sensitive to outliers, but it discards distance information between values.

group_zscore(x, group)
keeps the relative distances intact, which feels more “informative,” but it can still be influenced by group-level outliers.

My question is:
How do you decide when to use group_rank versus group_zscore in your signal design?
Do you think one is generally better for stability, while the other works better for preserving alpha strength? Or do you sometimes combine them in a preprocessing chain?

Would love to hear how the community balances these two tools in practice.
- [code_template] `group_rank(x, group)`
- [code_template] `group_zscore(x, group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
