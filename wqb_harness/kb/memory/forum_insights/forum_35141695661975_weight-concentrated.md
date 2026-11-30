---
title: "Weight concentrated问题的一些解决方法"
type: forum_insight
permalink: memory/forum_insights/forum_35141695661975_weight-concentrated
item_id: 35141695661975
votes: 0
tags: [forum, concentrated_weight]
---

# Weight concentrated问题的一些解决方法

## Observations
- [summary] 针对Weight concentrated的问题，结合论坛与群里大佬的讨论，主要有以下解决方法：

1. 调整设置里面的Truncation参数

2.使用ts_backfill,group_backfill等

3.使用ts_mean(alpha,day)，其中day一般小于5

4.使用trade_when(group_count(alpha,market)>40,alpha,-1)
- [code_template] `group_count(alpha,market)>40,alpha,-1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
