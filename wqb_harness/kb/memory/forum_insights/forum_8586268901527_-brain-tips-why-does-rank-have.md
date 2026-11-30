---
title: "[BRAIN TIPS] Why does rank have a smoothing effect?"
type: forum_insight
permalink: memory/forum_insights/forum_8586268901527_-brain-tips-why-does-rank-have
item_id: 8586268901527
votes: 0
tags: [forum, concentrated_weight]
---

# [BRAIN TIPS] Why does rank have a smoothing effect?

## Observations
- [summary] By saying “smoothing,” we mean that the rank function preserves the number order in a vector, and at the same time winsorizes (or limits) the extreme values of that vector.
For example, take alpha = [1 2 3 20 100]
You may think that because the stock at position 5 has the largest value, “I will go long because it will provide the most value.” But what about the magnitude? The numbers imply that if you have $126, you must use $100 to go long stock 5 (~80% of your total capital). So, your strategy would depend crucially on how stock 5 performs. But isn’t that too risky?
So now let’s apply the rank function to the alpha. rank(alpha) = [0, 0.25, 0.5, 0.75, 1]
This time you see that the stock with the largest weight occupies only 40% of your portfolio.
By using rank(alpha), you are still guaranteed that the large numbers should be long, the small numbers should be short and the long/short amount depends on the initial order. At the same time, no stocks can take too much money.
- [code_template] `rank(alpha)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
