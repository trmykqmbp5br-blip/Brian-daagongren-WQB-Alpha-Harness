---
title: "ts_backfill 报 does not support event inputs？先逐字段隔离，别整批废弃"
type: forum_insight
permalink: memory/forum_insights/forum_43753975863063_ts_backfill-does-not-support-e
item_id: 43753975863063
votes: 0
tags: [forum, general]
---

# ts_backfill 报 does not support event inputs？先逐字段隔离，别整批废弃

## Observations
- [summary] 看到不少帖子提到"Operator ts_backfill does not support event inputs"这条报错，想补充一个实测结论：这条报错是
字段特定的，不是一刀切
，先别整批废弃思路。

同一个字段，换一条路径可能就通了。
实测里 mean_surprise_value_eps_quarterly16 这个季值标量字段，vec_avg 之后做 ts_backfill(60) 完全合法，跑出来 SR 0.72。也就是说：先向量萃取成标量，再回填，event 字段也能转稳定持仓。

真正拒收的是"毒字段"。
那一批 6 个 ERROR 的元凶其实是带季节维度的多值字段——比如 stddev_estimate_eps_annual12_3、stddev_four_weeks_prior_eps_annual12_3，它们有多条季节/时间维度，是强 event 结构，ts_backfill 直接拒收。

定位毒字段的方法
：收到报错后，用一式单字段逐个隔离试（一条表达式只放一个候选字段，其余结构不变），先把毒字段锁定，再决定：

- 换一个数值型季值标量字段（可以 vec_avg → ts_backfill）；

- 或者先 vec_choose / vec_avg 萃取成标量再回填；

- 而不是因为一批里 6 个 ERROR 就把整个机制判死刑。

最后提醒：event / VECTOR 字段
必须
先 vec_choose(nth=0) / vec_avg 这类算子取标量，才能进任何二元运算，这是维度匹配的基本纪律，绕过去就是在制造隐性 NaN 或编译错误。
- [code_template] `ts_backfill(60)`
- [code_template] `vec_choose(nth=0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
