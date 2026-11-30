---
title: "【直通不通过】【Alpha灵感】基于Analyst的Alpha策略思考"
type: forum_insight
permalink: memory/forum_insights/forum_34536713194903_-alpha-analyst-alpha
item_id: 34536713194903
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, low_margin]
---

# 【直通不通过】【Alpha灵感】基于Analyst的Alpha策略思考

## Observations
- [summary] Alpha策略是一种传统的基本面分析策略，指通过衍生品对冲投资组合的系统性风险(β风险)，保留并获取超越市场基准的超额收益(α收益)。其理论基础源自资本资产定价模型(CAPM)，该模型将投资组合的总体收益分解为两部分：与市场系统性风险相匹配的市场收益(β收益)和来自投资管理者个人操作技巧的超额收益(α收益)。

Alpha策略的核心原理在于区分系统性风险和非系统性风险。系统性风险是由宏观经济、政治等全局性因素引起的，影响整个市场；非系统性风险则是特定公司或行业特有的风险。Alpha策略通过构建股票多头组合和股指期货空头组合，剥离系统性风险，专注于挖掘和利用非系统性风险带来的超额收益机会

ts_sum(anl4_ebitda_low/news_eod_close,240)，该指标通过EBITDA的运营能力极值与市场情绪(新闻收盘价)的关联性，反映公司基本面对股价的长期影响‌

图片因无法上传，此处列出下具体的值：

`Year   Sharpe  Turnover  Fitness  Returns   Drawdown   Margin     Long Count  Short Count 2018   -0.32   0.88%    -0.18   -4.01%   28.27%    -90.70‱    278     2261 2019   -0.17   0.56%    -0.06   -1.77%   11.82%    -63.32‱    292     2251 2020   -1.49   0.57%    -2.04   -23.43%   36.08%    -822.70‱   296     2205 2021   0.56   0.72%    0.48    9.00%    11.22%    249.26‱    263     2291 2022   19.75   0.41%    112.35   404.48%   0.67%     19,698.97‱  234     2421 2022   0.17   0.58%    0.11    5.71%    32.61%    198.50‱    208     2457 2023   2.89   0.31%    8.65    111.90%   2.01%     7,311.99‱   150     2517`

此表达式可以用于识别被低估的成长型企业，评估市场情绪对公司基本面的偏离程度

但是计算出来的值不太尽如人意，Fitness 和Sharpe的值低于标准值太多了，当我拉短时间长度，由 240的交易日分析周期 变为120时， Fitness 和Sharpe的值未改变，只有Weight concentration 的值变得更加超出标准值。

疑问与讨论：

1、怎样才能写出更好地关于Analyst的Alpha并使用？

2、怎样实现这类Alpha与其他常见类型Alpha的多因子结合？
- [code_template] `ts_sum(anl4_ebitda_low/news_eod_close,240)，该指标通过EBITDA的运营能力极值与市场情绪(新闻收盘价)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
