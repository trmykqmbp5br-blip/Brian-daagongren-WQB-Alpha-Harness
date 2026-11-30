---
title: "【Alpha Idea】从论坛的 Idea 到 RA 挖掘（结果篇）：一个 12 项全绿的 RA"
type: forum_insight
permalink: memory/forum_insights/forum_43692417507607_-alpha-idea-idea-ra
item_id: 43692417507607
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, low_margin]
---

# 【Alpha Idea】从论坛的 Idea 到 RA 挖掘（结果篇）：一个 12 项全绿的 RA

## Observations
- [summary] 上一篇《
从论坛的 Idea 到 RA 挖掘的全流程
》里，港股那条我卡在两处「差一点点」：3 年阶梯 Sharpe 1.58（门槛 1.58）、PC 0.7033（门槛 0.70）。

这篇是结果——
两处都过了
`MPaGM7Y6`
在线上的 12 项检查
全部 PASS
，Score −7.7227。但代价是
算子数从 5 变成 6
，突破了 5 算子预算。而这第 6 个算子
是真的省不掉
——这篇的重点其实是这件事。

一句话结论
：把因子合成从「
先加再排序
」改成「
先排序再加
」，Sharpe 直接 1.64 → 1.81，Fitness 1.32 → 1.49，Margin 25.33 → 27.21‱，Score +1.00 →
−7.72
。这是整轮研究里收益最大的一个改动，比扫 decay / truncation / 中性化加起来都大。

一、最终产物与线上实测

`MPaGM7Y6`

`group_rank(rsk70_mfm2_asetrd_anlystsn, industry) + group_rank(rsk70_mfm2_asetrd_earnqlty, industry) - group_rank(vec_avg(shrt3_bar), industry)`

Region
`HKG`
· Universe
`TOP800`
· Delay 1 · Neutralization
`INDUSTRY`
· decay 6 · truncation 0.04

Sharpe
1.81
· Fitness
1.49
· Margin
27.21‱
· 换手 6.25% · Drawdown 5.78% · effective pyramid = 2（
`HKG/D1/RISK`
×1.3 +
`HKG/D1/SHORTINTEREST`
×1.3）

平台 12 项检查实测明细（截图自 API 返回，未做任何修饰）

检查项

结果

实测值

门槛
- [code_template] `group_rank(rsk70_mfm2_asetrd_anlystsn, industry) + group_rank(rsk70_mfm2_asetrd_earnqlty, industry) - group_rank(vec_avg(shrt3_bar), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
