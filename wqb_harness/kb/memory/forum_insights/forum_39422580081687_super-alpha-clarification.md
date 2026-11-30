---
title: "SUPER ALPHA CLARIFICATION"
type: forum_insight
permalink: memory/forum_insights/forum_39422580081687_super-alpha-clarification
item_id: 39422580081687
votes: 0
tags: [forum, general]
---

# SUPER ALPHA CLARIFICATION

## Observations
- [summary] I wanted to clarify something about using bucket() in SuperAlpha combo expressions.
In regular alpha construction, I understand that we can use bucket(rank(signal), …) to create dynamic groups and then apply something like group_rank() without explicitly specifying groups like exchange or market.
For example:
A = bucket(rank(ALPHA), range="0,1,0.1")
group_rank(Another_signal, A)
Now I’m trying to apply a similar idea in a SuperAlpha combo context using generate_stats(), but I’m not sure if I’m doing it correctly.
Here’s what I attempted:
A = generate_stats(alphas);
B = A.short_value;
C = bucket(rank(A.long_count), range="0,1,0.1", skipBoth=False, NaNGroup=False)
group_rank(B, C)
My goal is to dynamically group alphas based on a statistic (like long_count) and then rank another statistic (short_value) within those groups.
However, I feel like I might be misunderstanding how grouping works in the combo setting.
Could you help clarify:
1. Whether bucket() can be used this way in SuperAlpha combos
2. If grouping across alphas using stats like this is valid
3. What the correct structure should be if I want to rank alphas conditionally based on another stat
- [code_template] `bucket(rank(signal), …) to create dynamic groups and then apply something like group_rank()`
- [code_template] `bucket(rank(ALPHA), range="0,1,0.1")`
- [code_template] `group_rank(Another_signal, A)`
- [code_template] `bucket(rank(A.long_count), range="0,1,0.1", skipBoth=False, NaNGroup=False)`
- [code_template] `group_rank(B, C)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
