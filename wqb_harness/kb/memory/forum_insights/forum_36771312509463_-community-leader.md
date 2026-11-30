---
title: "【Community Leader -因子构造 💎】质而不邪，使用ts_mean在analyst数据集构造预测偏差因子"
type: forum_insight
permalink: memory/forum_insights/forum_36771312509463_-community-leader
item_id: 36771312509463
votes: 0
tags: [forum, low_fitness, self_correlation]
---

# 【Community Leader -因子构造 💎】质而不邪，使用ts_mean在analyst数据集构造预测偏差因子

## Observations
- [summary] 适用数据：
analyst10等

数据分析：

发现EUR的D0和D1该数据集下有大量关于各种基本面指标的predicted surprise的数据，使用量不是很大，于是想尝试下仿照earnings surprise，构造一些低相关性的因子。

Alpha构建：
先通过AI了解一下大概的信息，确定构造的方向，大致方向和earnings surprise是一样的，predicted surprise和未来收率正相关。

尝试了常用的一些算子的处理，发现效果不是非常好，没有通过提交检验。最后，想起来使用最朴素的
ts_mean() + sign()
的方式处理下看看，没想到，有些字段的绿按钮亮了起来，至少可以作为一个ppa+atom。

Alpha改进：
后面可以使用group算子，或者signed_power算子进一步提升一下表现，让fitness达到1的水平。

其它：

1. EUR的D0和D1都有类似的数据字段，只是命名方式略有不同，测试了下，表现比较相似，相关性比较高

2. 因为数据离散的缘故，不同region可能对数据需要进行不同的backfill处理，以保证因子有效

3. 后续发现在其它一些数据集，比如options，ts_mean也可以得到一些可以过线的因子

【Community Leader -因子构造 💎】AI严选条件动量模版，点塔Sentiment – WorldQuant BRAIN

【Alpha灵感】基于short interest数据的跨交易所组合案例 – WorldQuant BRAIN
- [code_template] `ts_mean() + sign()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
