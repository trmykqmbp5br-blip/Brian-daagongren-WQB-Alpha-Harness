---
title: "【alpha经验】maxTrade OFF：一个开关解开 2Y-Sharpe 跷跷板的三域验证"
type: forum_insight
permalink: memory/forum_insights/forum_45082294389911_-alpha-maxtrade-off-2y
item_id: 45082294389911
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, low_2y_sharpe]
---

# 【alpha经验】maxTrade OFF：一个开关解开 2Y-Sharpe 跷跷板的三域验证

## Observations
- [summary] 写在前面
先讲一个被打脸的故事。我们的慢信号矿（订单失衡 eei）在四批格点后得出一个"定理"：水平版 sh 1.81/2Y 0.95 锁，Δ版 2Y 1.95/sh 1.34 锁——
2Y-sh 跷跷板，无双全格点
。两条腿各扶一门，怎么看都像信号本质。然后有人问了一句："maxTrade 试过关掉吗？" 一个开关，sh 2.76 + 2Y 2.36
同腿双过
，所谓跷跷板当场消失。这个帖子把这条"settings 钥匙"在三域的验证写完整，希望后来人别像我们一样把约束伪影当信号本质。
1、结果先行
表达式（FASTEXPR）：
`quantile(
group_rank(ts_rank(ts_backfill(eei, 120), 756), country),
driver = gaussian
) @ neutralization=COUNTRY, decay=90, maxTrade=OFF`
指标 值 门槛 结果
Sharpe 2.76 1.58 PASS
Fitness 1.85 1.00 PASS
2Y Sharpe 2.36 1.58 PASS
Sub-Universe Sharpe 1.45 —  PASS
Cluster 1.87 — PASS
Returns 6.6% — —
同批王座8 腿 4 腿七门全过
升级链的关键一格不是算子，是 settings 那
- [code_template] `group_rank(ts_rank(ts_backfill(eei, 120), 756), country)`
- [code_template] `ts_backfill(x, 120)`
- [code_template] `ts_rank(x, 756)`
- [code_template] `group_rank(…, country)`
- [code_template] `quantile(…, driver=gaussian)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
