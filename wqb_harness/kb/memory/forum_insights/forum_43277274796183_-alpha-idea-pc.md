---
title: "【Alpha Idea】同族稀释腿：一条降PC配方的破局、边界与24小时窗口"
type: forum_insight
permalink: memory/forum_insights/forum_43277274796183_-alpha-idea-pc
item_id: 43277274796183
votes: 0
tags: [forum, low_sharpe, self_correlation]
---

# 【Alpha Idea】同族稀释腿：一条降PC配方的破局、边界与24小时窗口

## Observations
- [summary] 一句话结论
：同一数据集里加一条"更短 horizon 的 bucket 标签腿"，可以把卡死在相关性上的高 Sharpe alpha 救活——但这条配方的有效期可能只有 24 小时：一旦池里出现同源结构，窗口即关闭。

一、核心 Idea

我们的 ASI/MINVOL1M/D1 挖矿遇到一堵墙：
`dl_riskfree_returns`
数据集里
`probability_label*`
家族字段（量化标签类，把未来收益分桶成 2~5 档概率）做出了 17 个 Sharpe 3.7~5.1 的高质量候选，但全部卡在
PROD_CORRELATION 0.758~0.934
——生产池里已有同源"标签字段"家族，这些候选本质上是在重复池里已有的收益暴露。

直觉是：Sharpe 高说明信号真实，被拒只是"长得太像池子里的别人"。与其推倒重来，不如
在同数据集内加一条结构不同、相关性更弱的腿来稀释主核的生产暴露
——像给一杯浓缩咖啡兑牛奶：咖啡因总量不变，但浓度降下来了。

关键机制假设：生产池中的同源结构大多基于
较长 horizon（20~60 天）
的标签；若稀释腿选用
更短 horizon（5 天）
的 bucket 标签，其收益序列与池内长窗结构的相关性天然更低，稀释效果最好。

二、数据处理

数据集：
`dl_riskfree_returns`
（ASI/D1/MINVOL1M），纯风险中性收益基准源。

主核字段
：
`probability_label3_4quantile_60day_ohlcv`
（未来收益 3/4 分位标签，60 天窗口）——winsorize(std=3) 后 ts_zscore 20 天，按 subindustry 分组中性化；

稀释腿字段
：
`quantile_label_2bucket_5day_ohlcv_2`
（2-bucket 标签，
5 天窗口
）、
`quantile_label_1bucket_5day_ohlcv_2`
、
`quantile_label_2bucket_20day_ohlcv`
、
`2bucket_60day`
等（对照实验用）；

形态选择
：腿一律
`winsorize(std=3) → ts_zscore(20) → group_zscore(market)`
（zscore 形态）；对照 rank 形态（
`ts_rank(ts_backfill, 20)`
）；

组合方式
：主核转 group_zscore(subindustry) 后与腿相加，外层再
`group_neutralize(densify(subindustry))`
收口。

三、实现方式与迭代

成功表达式（提交版）：

`group_neutralize((
group_zscore(ts_zscore(winsorize(probability_label3_4quantile_60day_ohlcv,std=3),20), densify(subindustry))
+ group_zscore(ts_zscore(winsorize(quantile_label_2bucket_5day_ohlcv_2,std=3),20), densify(market))
), densify(subindustry))`

但这条路是试错试出来的，前三轮全失败：
- [code_template] `winsorize(std=3)`
- [code_template] `winsorize(std=3) → ts_zscore(20) → group_zscore(market)`
- [code_template] `ts_rank(ts_backfill, 20)`
- [code_template] `group_zscore(subindustry)`
- [code_template] `group_neutralize(densify(subindustry))`
- [code_template] `group_zscore(ts_zscore(winsorize(probability_label3_4quantile_60day_ohlcv,std=3),20), densify(subindustry))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
