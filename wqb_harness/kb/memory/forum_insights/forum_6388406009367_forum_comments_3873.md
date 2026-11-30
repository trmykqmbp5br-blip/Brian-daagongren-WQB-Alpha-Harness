---
title: "forum_comments_3873"
type: forum_insight
permalink: memory/forum_insights/forum_6388406009367_forum_comments_3873
item_id: 6388406009367
votes: 11
tags: [forum, concentrated_weight]
---

# forum_comments_3873

## Observations
- [summary] Decay does not change the input values, it performs a weighted average on the output of your Alpha. The output of your Alpha is a
vector of weights
. The value of the weights get smoothened by the Decay operator.
As a crude example- if in the recent 5 days, the Alpha provides weight of 0, 0.2, 0.4, 0.6, 0.8  to one stock. So Alpha[Today] = 0.8, Alpha [today -1] = 0.6 and so on.

Then after Decay = 5. The Alpha[Today] will be replaced by
alpha_modified = (5*alpha[today] + 4*alpha[today-1] + ... + 1*alpha[today-4]) / 15 = 0.53
No specific reason for default setting of 4.

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
