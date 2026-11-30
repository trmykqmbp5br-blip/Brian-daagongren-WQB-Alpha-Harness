---
title: "[BRAIN TIPS] Universe, pasteurize and cross-operations influence"
type: forum_insight
permalink: memory/forum_insights/forum_9028875206167_-brain-tips-universe-pasteuriz
item_id: 9028875206167
votes: 0
tags: [forum, general]
---

# [BRAIN TIPS] Universe, pasteurize and cross-operations influence

## Observations
- [summary] Universe
: One important concept of an alpha is universe. The universe defines the set of working instruments. Alpha performance often changes on different universes. Robust alpha ideas show strong signals across universes. However, there are certain alpha ideas that are validated only on specific universes. Keep that in mind when you are creating alphas.
Following the principles of robustness, the BRAIN operators are designed in such a way that they are independent from the working universes (working across the universes) and the universe constraint function is only applied at the last step to create the final alpha (default behavior) or when it is requested. In other words, alpha expression ideas are applied to all the stocks available in the market by default. However, we also provide the functions that allow you to limit alpha action in the working universe.
Pasteurize:
The pasteurize function uses the universe information and then assigns inaccessible value (NaN) to all the instruments outside the working universe. In fact, it is the last function added automatically to your expression. Using the function with auto-pasteurize will apply pasteurize on the data beforehand as the input (e.g., neutralization, rank).
The pasteurize function allows you to create new universe limited operations. Take the group_rank operation: The regular group_rank( data,sector) will try to perform ranking across the US market where we have valid data — about 10,000 stocks — independent from the universe that you have selected. However, the group_rank( pasteurize(data),sector) will try to rank at most 3,000 stocks on the TOP3000 universe and 200 stocks on the TOP200. The different behavior leads to different performance.
Cross-universe operations:
The pasteurize function has influenced your result if the operators require the computation across universes such as all group functions (group_rank, group_mean
- [code_template] `group_rank( data,sector)`
- [code_template] `group_rank( pasteurize(data),sector)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
