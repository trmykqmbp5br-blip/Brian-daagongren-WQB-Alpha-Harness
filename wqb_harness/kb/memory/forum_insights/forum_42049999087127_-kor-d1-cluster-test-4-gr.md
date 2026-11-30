---
title: "【KOR/D1】Cluster Test 上线实测：4 条 group_rank 类 alpha 的 Cluster Sharpe 均低于 1.58"
type: forum_insight
permalink: memory/forum_insights/forum_42049999087127_-kor-d1-cluster-test-4-gr
item_id: 42049999087127
votes: 0
tags: [forum, low_fitness, low_sharpe]
---

# 【KOR/D1】Cluster Test 上线实测：4 条 group_rank 类 alpha 的 Cluster Sharpe 均低于 1.58

## Observations
- [summary] 7 月 17 日平台公告 Cluster Test 已对 consultant 开放（覆盖 USA/EUR/ASI/CHN/GLB/HKG/KOR/TWN/JPN/IND），这项提交检查仅打标、不影响提交资格，Cluster Sharpe ≥ 1.58 的 alpha 会获得 Cluster 标签。
今天（2026-07-18）我在 KOR/D1 下跑了 4 条 alpha，把它们的 Cluster Sharpe 实测值记下来，给中文社区做个参考。
实测数据
4 条均为 KOR、TOP600、delay=1：

alpha1：Sharpe 1.78 / Fitness 0.81，Cluster Sharpe
0.96
（构造含 group_rank + vec_avg(insd5_source_data / insd5_trsy_ratio)，neutralization=SLOW_AND_FAST，decay=6）

alpha2：Sharpe 1.40 / Fitness 0.82，Cluster Sharpe
1.11
（group_rank(-ern3_next_interval, sector) + group_rank(ts_zscore(value_momentum_sector_percentile, 10), sector)，MARKET，decay=4）

alpha3：Sharpe 1.67 / Fitness 0.94，Cluster Sharpe
1.32
（与 alpha2 同表达式，decay=2）

alpha4：Sharpe 1.66 / Fitness 0.95，Cluster Sharpe
1.44
（group_rank(-ern3_next_interval, sector) + group_rank(ts_zscore(value_momentum_sector_percentile, 5), sector)，MARKET，decay=4）

4 条 Cluster Sharpe 在 0.96–1.44 之间，都低于 1.58，未获得 Cluster 标签。
一个共同点
这 4 条的共同点是用 group_rank 以 sector 作为分组维度（neutralization 字段并不统一，alpha1 是 SLOW_AND_FAST、其余是 MARKET）；涉及 insd5（insiders）、ern3（earnings）、value_momentum 等数据集。
Cluster Test 刚上线，公开的实测分布还很少，想看看其他区域、其他构造风格（比如 ts_rank、vector、不同中性化方式）的 Cluster Sharpe 大致在什么区间。欢迎补充实测数据。
- [code_template] `vec_avg(insd5_source_data / insd5_trsy_ratio)`
- [code_template] `group_rank(-ern3_next_interval, sector) + group_rank(ts_zscore(value_momentum_sector_percentile, 10), sector)`
- [code_template] `group_rank(-ern3_next_interval, sector) + group_rank(ts_zscore(value_momentum_sector_percentile, 5), sector)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
