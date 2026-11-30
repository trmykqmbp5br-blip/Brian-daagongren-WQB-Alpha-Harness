---
title: "【GLB D1 Power Pool 实测】数据类别 × 中性化对照：11 个已提交 Alpha 的复盘"
type: forum_insight
permalink: memory/forum_insights/forum_42371040658583_-glb-d1-power-pool
item_id: 42371040658583
votes: 0
tags: [forum, low_fitness, low_sharpe, concentrated_weight]
---

# 【GLB D1 Power Pool 实测】数据类别 × 中性化对照：11 个已提交 Alpha 的复盘

## Observations
- [summary] GLB/D1 Power Pool 主题要求 TOPDIV3000 + 五种中性化之一（Slow/Fast/Slow+Fast/Crowding/RAM），PV1/MODEL110 被排除后，很多人在问"到底哪些数据类别还有信号、中性化该怎么配"。分享一下我这周在 GLB D1 上实测的数据（11 个已提交的 Regular Alpha，平台默认 IS 区间）。

统一实验骨架

所有 Alpha 共用同一模板：
`winsorize(ts_backfill(单字段, 120), std=4)`
打底，外层套一个时序算子（≤4 个 operator），decay/truncation 固定。这样对照组只差"类别 × 中性化 × 外层算子"。

实测矩阵（GLB / TOPDIV3000 / delay 1）

ANALYST（analyst69）@ REVERSION_AND_MOMENTUM：IS Sharpe 1.22–1.24，fitness 0.70–0.84 ✅

FUNDAMENTAL（fundamental17/31、earnings3）@ REVERSION_AND_MOMENTUM：IS Sharpe 1.00–1.07，fitness 0.41–0.63 ✅

INSIDER（insider_agg_matrix）@ REVERSION_AND_MOMENTUM：IS Sharpe 1.16，fitness 0.62 ✅

INSTITUTIONS（institutions6）@ CROWDING：IS Sharpe 1.04–1.05，fitness 0.49–0.96 ✅

全部通过 GLB 区域检查（AMER/EMEA/APAC 三区域 Sharpe 都达标），提交时也过了 7 月新上线的 Cluster Test。

三个观察

中性化确实改变类别优先级
。论坛里有数据点：macro27_other551 @ FAST 下 8/8 全部 FAIL（区域 Sharpe 全不达标）。而我上面的 ANALYST/FUNDAMENTAL/INSIDER 在 REVERSION_AND_MOMENTUM 下能过，INSTITUTIONS 在 CROWDING 下能过——同样的 TOPDIV3000 环境，类别 × 中性化组合不同，结果从全挂到全过。

同类别内 fitness 差异可能很大
。institutions6 两个变体 fitness 0.49 vs 0.96——同一 dataset、同一中性化，换字段和算子，fitness 翻了近一倍。选类别之前，先把单字段 × 外层算子的组合扫一遍更划算。

单字段模板在 GLB D1 上够用
。11 个都是单字段 + ≤4 算子，全部过检查，不需要一上来就多字段复合。

待补充的问题

我目前只覆盖了 REVERSION_AND_MOMENTUM 和 CROWDING 两种中性化。Slow Factors / Fast Factors / Slow+Fast / RAM 下表现如何？如果有人做了对照，欢迎补充，我打算继续把矩阵填满。
- [code_template] `winsorize(ts_backfill(单字段, 120), std=4)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
