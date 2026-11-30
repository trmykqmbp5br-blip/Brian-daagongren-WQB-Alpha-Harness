---
title: "TIE BREAKER: Relationship between various basic time series operators and how to utilize it to increase 'operators used'"
type: forum_insight
permalink: memory/forum_insights/forum_30655199702679_tie-breaker-relationship-betwee
item_id: 30655199702679
votes: 0
tags: [forum, general]
---

# TIE BREAKER: Relationship between various basic time series operators and how to utilize it to increase 'operators used'

## Observations
- [summary] New consultants often find it difficult to use new operators as familiarity with them takes time. But, once you are familiar in using 'ts_zscore' you can increase your operator used by using other operators to simulate it exactly.

Here are 2 ways to achieve this:

ts_zscore(x,d)= (ts_av_diff(x,d)/ts_std_dev(x,d))*C(d)

ts_zscore(x,d)= (x-ts_mean(x,d))/ts_std_dev(x,d))*C(d)

So, by ts_zscore you should be able to increase your operator count further by 3 ts operators.
It should be helpful especially for GOLD consultants. This can be inspiration to find similar tye of relations between other operators and improve the tie breaker criteria.
Missing piece: Can you guess what is C(d)? , it is a function of days d. Let me know if you can not figure it out. I will add it in comments.
- [code_template] `ts_zscore(x,d)= (ts_av_diff(x,d)/ts_std_dev(x,d))*C(d)`
- [code_template] `ts_zscore(x,d)= (x-ts_mean(x,d))/ts_std_dev(x,d))*C(d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
