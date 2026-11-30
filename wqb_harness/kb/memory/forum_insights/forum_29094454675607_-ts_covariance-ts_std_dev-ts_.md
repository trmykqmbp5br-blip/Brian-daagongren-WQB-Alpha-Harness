---
title: "用ts_covariance 和ts_std_dev 生成ts_corr"
type: forum_insight
permalink: memory/forum_insights/forum_29094454675607_-ts_covariance-ts_std_dev-ts_
item_id: 29094454675607
votes: 0
tags: [forum, general]
---

# 用ts_covariance 和ts_std_dev 生成ts_corr

## Observations
- [summary] genius计划更新了运算符，有的同学ts_corr没有了，但是有ts_covariance和ts_std_dev

ts_corr(x,y,d)可以用ts_covariance(x,y,d)/(ts_std_dev(x,d)*ts_std_dev(y,d))代替
- [code_template] `ts_corr(x,y,d)可以用ts_covariance(x,y,d)/(ts_std_dev(x,d)*ts_std_dev(y,d))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
