---
title: "【内容不符直通不通过】【Alpha灵感】Based on 分析师 “上调预期次数” 因子的优化"
type: forum_insight
permalink: memory/forum_insights/forum_34406025315223_-alpha-based-on
item_id: 34406025315223
votes: 0
tags: [forum, general]
---

# 【内容不符直通不通过】【Alpha灵感】Based on 分析师 “上调预期次数” 因子的优化

## Observations
- [summary] 概述：围绕 anl4_basicconafv110_pu（The number of upper estimations，Category: Analyst / Analyst Estimates）逐步优化 Alpha因子 的总结。

一. 初版因子在市值内做组内中性化（group_neutralize）尝试

选取 Category: Analyst / Analyst Estimates下的anl4_basicconafv110_pu作为原始数据集，作以下处理：

因子处理解释：anl4_basicconafv110_pu: The number of upper estimations（上调预测次数），这个因子捕捉的是分析师对公司未来盈利或财务指标的上调预测次数，然后做个vec_avg处理以得到一个综合指标，然后对缺失值进行回填（ts_backfill，回填 120 天），接着winsorize处理，消除极端值，ts_mean计算过去 120 天的均值以得到一个长期的趋势，最后按市值大小进行分组处理，在每个组内做中性化处理。

跑出的IS Summary效果一般，alpha因子只达到Average level，有进一步优化的空间。

二. 第二版因子在市值内做组内排名（group_rank）

在第二版里，前面的步骤与第一版一致，唯一差别是最后一步，尝试使用group_rank对市值组内排名比较：

然后看下回测效果，各项值有明显提高，alpha因子也达到了Excellent的level：

三. 为了测试能否进一步提高因子回测质量，决定采用group_rank + group_neutralize 的组合策略，采用的顺序是先中性化再排名（neutralize => rank），前面的步骤不变：

a. 数据构造

vec_avg(anl4_basicconafv110_pu) => 平均分析师上调次数

ts_backfill(..., 120) => 回填缺失

winsorize(..., std=4) => 去极值

ts_mean(..., 120) => 取 120 天均值

b. 第一次分组操作：neutralize中性化, group_neutralize(…, densify(bucket(rank(cap), range='0.1, 1, 0.1')))

c. 第二次分组操作：rank排名, group_rank(group_neutralize(...), densify(bucket(rank(cap), range='0.1, 1, 0.1’)))

这个结果比较出乎我意料之外，回测的指标并没有更好，甚至偏弱，原以为先 neutralize 再 rank
- [code_template] `vec_avg(anl4_basicconafv110_pu)`
- [code_template] `ts_backfill(..., 120)`
- [code_template] `winsorize(..., std=4)`
- [code_template] `ts_mean(..., 120)`
- [code_template] `group_neutralize(…, densify(bucket(rank(cap), range='0.1, 1, 0.1')))`
- [code_template] `group_rank(group_neutralize(...), densify(bucket(rank(cap), range='0.1, 1, 0.1’)))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
