---
title: "【alpha经验】特质反转×STAT中性化：全场最高 sh 3.47 的中性化域选择拆解"
type: forum_insight
permalink: memory/forum_insights/forum_45082285869591_-alpha-stat-sh-3
item_id: 45082285869591
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, low_2y_sharpe]
---

# 【alpha经验】特质反转×STAT中性化：全场最高 sh 3.47 的中性化域选择拆解

## Observations
- [summary] 写在前面
这条矿的 Sharpe 是全场历史最高的 3.47，但它的故事不是"挖到了一个好字段"，而是一个
中性化域选择
的教学案例：同一个表达式骨架，INDUSTRY 中性化下 sh 2.71、2Y 1.38 恒死；换到 STAT 下 sh 3.21、2Y 1.68 破锁；再把窗拉长到 756，sh 3.47、2Y 1.85。三级升级，每一级都只动了一个轴。把字段、经济逻辑、每层算子和定律写清楚。
1、结果先行
表达式（FASTEXPR）：
`-quantile(
ts_rank(ts_backfill(pv47, 120), 252),
driver = uniform
) @ neutralization=STAT, decay=25, maxTrade=OFF`
指标 值 门槛 结果
Sharpe 3.47 1.58 PASS（全场历史最高）
Fitness 1.64 1.00 PASS
2Y Sharpe 1.85 1.58 PASS
Sub-Universe Sharpe 2.08 — PASS
Turnover 38 – 41% — 高换手反转
Self-Corr 0.315 < 0.7
PASS（本地实测） 升级链
（三级）：级 当级钥匙
Sharpe Fitness 2Y
1 INDUSTRY 基座（rank252 反 × d30） 2.71 — 1.38 ✗ 2
- [code_template] `ts_rank(ts_backfill(pv47, 120), 252)`
- [code_template] `ts_backfill(x, 120)`
- [code_template] `ts_rank(x, 252)`
- [code_template] `quantile(…, driver=uniform)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
