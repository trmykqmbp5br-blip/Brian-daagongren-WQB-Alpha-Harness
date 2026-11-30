---
title: "【IQC 加油站】Alpha Examples + New Dataset Available"
type: forum_insight
permalink: memory/forum_insights/forum_23934004353687_-iqc-alpha-examples-new-da
item_id: 23934004353687
votes: 0
tags: [forum, concentrated_weight]
---

# 【IQC 加油站】Alpha Examples + New Dataset Available

## Observations
- [summary] Alpha Example 1:网络依赖 Network Dependence

Alpha Idea

在BRAIN的一个数据字段pv13_ustomergraphrank_hub_rank中，更高的hub score表示一家公司的客户拥有更多的关联联系，而较低的得分则表明合作伙伴集中度更高。如果一家公司的客户拥有较低的hub score，这意味着他们的合作伙伴较少，可能更依赖该公司。这对股票来说可能是正面的，因为它表明公司被替换的风险较低。因此，长期投资这类股票可能是个好主意。

Implementation

长期持有过去两年内Hub_Score得分低的公司的股票。

Alpha Enhancement

在表达式上使用一些横截面操作符(Cross-sectional operators)是否可以提高表现？

`-ts_mean(pv13_ustomergraphrank_hub_rank,504)`

延展阅读Cross Sectional Operators都有什么? 点击
Operators | WorldQuant BRAIN

Settings:

Alpha Example 2: 没有消息不是好消息

Alpha Idea

如果一只股票的情绪长时间不变，这只股票在未来可能相对其他股票表现不佳。

Implementation

使用 'ts_std_dev' 来计算情绪随时间的波动。用过去一个季度的数据回填，以确保有足够的数据覆盖。

Alpha Enhancement

在表达式上使用一些横截面操作符(Cross-sectional operators)是否可以提高表现？

`ts_std_dev(ts_backfill(snt_social_value,60),60)`

Setting

二、全新开放的数据集：Growth Valuation Model

数据集描述：

增长估值模型数据集是一种股票排名模型，使用人工智能模型将多个估值比率组合成一个全面的相对估值度量。

每个比率都有权重，对于给定股票来说，最关键的比率对最终得分的影响最大。

数据集包括来自报告的实际数据和模型预测的信息。

需要理解的关键概念：

内在价值：基于历史财务表现和未来展望显示股票的实际价值。内在价值通常使用估值模型估算，并且，与市场价值一起，它可以提示股票的低估和高估。

稳态：在折现现金流（DCF）估值模型中代表增长率、股息支付比率等未发生变化的时期。在稳态期的无尽现金流（永续期）随后被捕获为终值。

折现率：用于将未来现金流折现至其现值的利率。

</
- [code_template] `ts_mean(pv13_ustomergraphrank_hub_rank,504)`
- [code_template] `ts_std_dev(ts_backfill(snt_social_value,60),60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
