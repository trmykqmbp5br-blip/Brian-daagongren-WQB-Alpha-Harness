---
title: "我的world quant量化日志"
type: forum_insight
permalink: memory/forum_insights/forum_32985496315415_-world-quant
item_id: 32985496315415
votes: 0
tags: [forum, high_turnover, self_correlation]
---

# 我的world quant量化日志

## Observations
- [summary] 注意，低相关性很重要，

我发现在使用group_rank的时候能够使得数据分布更加均匀

rank(cap)

先对股票市值(cap)进行全市场排序

比如1000支股票，市值最大的rank=1000，最小的rank=1

trade_when(ts_arg_max(close, 5) == 0, group_rank(ts_mean(winsorize(ts_backfill(vec_avg(anl4_basicconafv110_pu), 120), std=4), 120),densify(bucket(rank(cap), range='0.1, 1, 0.1'))), -1)

trade_when(x, y, z)  trade_when（x， y， z）
base  基础
Used in order to change Alpha values only under a specified condition and to hold Alpha values in other cases. It also allows to close Alpha positions (assign NaN values) under a specified condition
用于仅在指定条件下更改 Alpha 值，并在其他情况下保存 Alpha 值。它还允许在指定条件下关闭 Alpha 位置 （分配 NaN 值）
This operator may help reduce correlation and reduce turnover.
此运算符可能有助于减少相关性并减少人员流动率
Trade_When (x=triggerTradeExp, y=AlphaExp, z=triggerExitExp)
Trade_When （x=triggerTradeExp， y=AlphaExp， z=triggerExitExp）

If triggerExitExp > 0, Alpha = NaN.
如果 triggerExitExp > 0，则 Alpha = NaN。

Else if triggerTradeExp > 0, Alpha = AlphaExp;
否则，如果 triggerTradeExp > 0， Alpha = AlphaExp;

else, Alpha = previousAlpha
否则，Alpha = previousAlpha

This operator may help reduce correlation and reduce turnover.
此运算符可能有助于减少相关性并减少人员流动率。

rp_css_dividends这个字段是dividends”（股息/红利）是指上市公司将部分利润以现金或股票形式分配给股东的行为。以下是关于股息的详细分类和相关知识：

如何去测试数据集的更新频率和其他事项

https://support.worldquantbrain.com/hc/en-us/community/posts/11807866133911--BRAIN-TIPS-6-ways-to-quickly-evaluate-a-new-dataset

了解brain中的数据
https://platform.worldquantbrain.com/learn/documentation/create-alphas/data
- [code_template] `rank(cap)`
- [code_template] `trade_when(ts_arg_max(close, 5) == 0, group_rank(ts_mean(winsorize(ts_backfill(vec_avg(anl4_basicconafv110_pu), 120), std=4), 120)`
- [code_template] `bucket(rank(cap), range='0.1, 1, 0.1'))), -1)`
- [code_template] `trade_when(x, y, z)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
