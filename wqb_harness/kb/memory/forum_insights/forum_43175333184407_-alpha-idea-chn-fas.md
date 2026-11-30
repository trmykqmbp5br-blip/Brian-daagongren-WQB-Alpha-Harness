---
title: "【Alpha Idea】CHN 散户调仓权重反转因子:从 FASTEXPR 到 Python 的一次 Robust Universe 失败修复"
type: forum_insight
permalink: memory/forum_insights/forum_43175333184407_-alpha-idea-chn-fas
item_id: 43175333184407
votes: 0
tags: [forum, low_fitness, low_sharpe, low_robust_universe_sharpe, concentrated_weight]
---

# 【Alpha Idea】CHN 散户调仓权重反转因子:从 FASTEXPR 到 Python 的一次 Robust Universe 失败修复

## Observations
- [summary] 一、核心 Idea(灵感来源)

灵感来源
:行为金融文献 + 平台字段观察。我在研究 OTHER 金字塔数据集时注意到
`oth561_basic_stat_buy_rebalancing_weight`
(散户/零售资金对个股的调仓买入权重)存在大量短期脉冲:散户资金集中买入某只股票,往往是注意力驱动(FOMO、追涨)而非基本面判断。

为什么可能带来超额收益
:散户过度买入 → 短期价格高估 → 均值回归。即"注意力驱动买入 + 短期反转"逻辑,这是被多篇经典论文验证过的异象:

Kaniel, Saar & Titman (2008)

Individual Investor Trading and Stock Returns
:个人投资者净买入对短期未来收益有预测力,呈反转特征;

Barber & Odean (2008)

All That Glitters
:注意力驱动的散户买入系统性高估;

LSV (1992)
羊群效应框架:散户同向调仓在行业内聚集,形成可交易的拥挤信号。

构建逻辑(3 步)
:

`① 平滑:近 10 日调仓买入权重均值 → ts_mean(·,10) / np.nanmean(x[-10:], axis=0)
② 截面化:行业内横向比较 → group_zscore(·, industry) / cs_rank(·)
③ 反转:权重高 → 做空,取负 → 负号`

二、数据处理

Dataset

OTHER 金字塔(oth561 系列,散户资金流)

关键字段

`oth561_basic_stat_buy_rebalancing_weight`
(VECTOR,调仓买入权重)

清洗 1:缺失值

该字段对多数股票稀疏(无调仓事件=NaN)。FASTEXPR 的
`ts_mean`
对缺失是隐式规则(黑盒);Python 版用
`np.nanmean`

显式
处理:窗口内只要有有效值就输出均值,全部缺失才输出 NaN,信号覆盖面更大。

清洗 2:去偏态

原始权重分布高度偏态厚尾(单日调仓产生极端尖峰)。截面化用百分位排名
`cs_rank`
(输出 [0,1])替代 z-score,对极端值天然稳健。

对齐

日频数据,回测区间 2014-01-01 ~ 2023-12-31,2411 个交易日。

三、实现方式

3.1 原始 FASTEXPR 版本(ID: RR7wEkgn)

完整表达式
(3 个算子:ts_mean / group_zscore / 取负):

`-group_zscore(ts_mean(oth561_basic_stat_buy_rebalancing_weight, 10), industry)`

Setting 面板
:CHN / TOP2000U / D1 / decay=8 / truncation=0.05 / STATISTICAL 中性化 / pasteurization ON / max_trade OFF

In-Sample 表现(常规检查全绿)
:

指标

值

门槛

Sharpe

3.59

2.07 ✅

Fitness
- [code_template] `ts_mean(·,10) / np.nanmean(x[-10:], axis=0)`
- [code_template] `group_zscore(·, industry) / cs_rank(·)`
- [code_template] `group_zscore(ts_mean(oth561_basic_stat_buy_rebalancing_weight, 10), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
