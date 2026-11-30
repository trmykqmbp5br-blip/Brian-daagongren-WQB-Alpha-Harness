---
title: "【Alpha Idea】给一个 is_not_finite 因子做'尸检'：它一次 INF 都没见过，真正数的是'这只股票上市多久了'——KOR 缺失值计数 1.46 的三层拆解（59 次同设置回测）"
type: forum_insight
permalink: memory/forum_insights/forum_43696865237911_-alpha-idea-is_not_finite
item_id: 43696865237911
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, low_2y_sharpe, low_margin]
---

# 【Alpha Idea】给一个 is_not_finite 因子做"尸检"：它一次 INF 都没见过，真正数的是"这只股票上市多久了"——KOR 缺失值计数 1.46 的三层拆解（59 次同设置回测）

## Observations
- [summary] 区域 / 延迟 / 类型：
KOR · TOP600 · D1 · Regular Alpha（Power Pool Alpha）
数据集：
intraday_pv_feats（单数据集，1 个字段
`corr_high_price_with_volume`
）
已提交 alpha：
`akb1ArPw`
—— Sharpe 1.46 / Fitness 1.26 / Turnover 6.33% / Margin 29.4bp / 2Y Sharpe 2.10 / Sub-universe Sharpe 1.28 / Investability Sharpe 1.45
ppa_failed_count = 0，
ra_failed_count = 1
（LOW_SHARPE：1.46 < 常规门槛 1.58，作为 Power Pool Alpha 提交），Production Correlation = 0.65，Self Correlation = 0.40
金字塔：
KOR/D1/PV（倍率 1.4）

`reverse(group_rank(ts_sum(is_not_finite(corr_high_price_with_volume), 504), subindustry))`

4 个算子，其中
`is_not_finite`
是平台上很冷门的算子。提交时我的研究笔记
- [code_template] `group_rank(ts_sum(is_not_finite(corr_high_price_with_volume), 504), subindustry))`
- [code_template] `ts_sum(is_nan(x), W)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
