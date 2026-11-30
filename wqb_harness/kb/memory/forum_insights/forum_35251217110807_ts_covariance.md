---
title: "ts_covariance的应用"
type: forum_insight
permalink: memory/forum_insights/forum_35251217110807_ts_covariance
item_id: 35251217110807
votes: 0
tags: [forum, general]
---

# ts_covariance的应用

## Observations
- [summary] ts_covariance(y, x, d) Returns covariance of y and x for the past d days
它计算两个变量 y 和 x 在过去 d 天的协方差。
在scl数据集中，total_dis_likes、total_likes字段，可以使用这个operator生成主信号。
- [code_template] `ts_covariance(y, x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
