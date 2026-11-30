---
title: "[BRAIN TIPS] Improve your alphas with Custom Neutralization"
type: forum_insight
permalink: memory/forum_insights/forum_13914677572887_-brain-tips-improve-your-alphas
item_id: 13914677572887
votes: 0
tags: [forum, general]
---

# [BRAIN TIPS] Improve your alphas with Custom Neutralization

## Observations
- [summary] What is neutralization?
Neutralization is a risk reduction technique that allocates capital equally on long and short position to neutralize the effect of events that drive prices of stocks within the selected group. For detailed explanation of how neutralization work, you can refer to
this post

Usual neutralization method:
Since no neutralization alphas are strongly discouraged, you may already notice that your alphas are neutralized by default with neutralization options of "MARKET", "SECTOR", "INDUSTRY" and "SUBINDUSTRY".

Custom Neutralization:
In addition to those common options, you can also use "group_neutralize()” operator to neutralize your alpha on a self-defined group instead.

Example of custom neutralization:

CUSTOM_GROUP = floor(rank(cap)*4.99);

group_neutralize(alpha, CUSTOM_GROUP)

Idea explanation:

You first make “rank(cap)” vector of the instruments scale from 0 to 1.

Multiply by 4.99 to expand the scale from 0 to 4.99.

Divide all instruments into 5 buckets by using floor() operator, scaling form 0 to 4. Since we used floor() operator, all vectors are integers now. Now we have made quantile groups, based on market cap.

The rationale behind this procedure is that, you assume there are some risks related to a company’s market capitalization thus stocks with similar size would bear the same risk. By neutralizing on the group, we mitigate that risk factor from our alpha.

Double Neutralization:
- [code_template] `rank(cap)*4.99)`
- [code_template] `group_neutralize(alpha, CUSTOM_GROUP)`
- [code_template] `rank(cap)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
