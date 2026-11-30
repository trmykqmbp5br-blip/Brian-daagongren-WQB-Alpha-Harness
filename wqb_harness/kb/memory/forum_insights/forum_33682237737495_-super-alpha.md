---
title: "[Super Alpha] 新人学习，整理征文策略"
type: forum_insight
permalink: memory/forum_insights/forum_33682237737495_-super-alpha
item_id: 33682237737495
votes: 0
tags: [forum, high_turnover, self_correlation]
---

# [Super Alpha] 新人学习，整理征文策略

## Observations
- [summary] https://support.worldquantbrain.com/hc/zh-cn/community/posts/32451124312599

整理各位前辈的策略，并使用 三维度质量控制 结合自己的一些策略，成功提交出自己的第一个super alpha，值得新人学习

一、基础筛选策略

1. ​
因子拼图策略
​（ZL29184）

​
核心逻辑
：筛选同质化Alpha降低组合冲突

​
表达式
：

`not(own) && universe=='TOP3000' && neutralization=='SECTOR' && dataset_count==1 && in(datasets,"fundamental6")`

​
关键参数
：
`Selection Handling=Positive`
,
`Selection Limit=6-20`
（动态调整）

​
优化方向
：增加
`os_start_date>"2023-01-01"`
避免失效因子，按Universe规模加权

2. ​
三维度质量控制
​（JB71859）

​
表达式
：

`(self_correlation<=0.5) * prod_correlation.between(0.15,0.6) * turnover.between(0.08,0.3) * pow(long_count+short_count,0.7)`

​
创新点
：相关性阈值随市场波动动态计算：
`corr_threshold = 0.6 - ts_std_dev(market_volatility,252)*0.1`

二、加权优化策略

1. ​
分层换手率加权
​（ZS59763）

​
表达式框架
：

`((turnover<0.07&&turnover>0.05)||(turnover<0.15&&turnover>0.13)||(turnover<0.12&&turnover>0.09)) && operator_count>3 && operator_count<13 /(turnover*s_log_1p(turnover)*sigmoid(self_correlation)*sigmoid(prod_correlation)*abs(long_count-short_count))`

核心函数
：
`turnover_binning()`
实现换手率自适应分箱（避免硬编码）

​
权重设计
：
`log(long_c`
- [code_template] `ts_std_dev(market_volatility,252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
