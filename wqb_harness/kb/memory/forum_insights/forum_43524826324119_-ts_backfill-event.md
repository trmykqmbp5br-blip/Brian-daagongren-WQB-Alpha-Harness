---
title: "【经验】ts_backfill 拒收 event 输入：报错是字段特定的，别整体废弃思路"
type: forum_insight
permalink: memory/forum_insights/forum_43524826324119_-ts_backfill-event
item_id: 43524826324119
votes: 0
tags: [forum, general]
---

# 【经验】ts_backfill 拒收 event 输入：报错是字段特定的，别整体废弃思路

## Observations
- [summary] 【经验】ts_backfill 拒收 event 输入：报错是字段特定的，别整体废弃思路

收到 "Operator ts_backfill does not support event inputs" 时，先别把整条表达式废掉。这个报错经常是某个"毒字段"引发的，不是方案本身不成立。实测两个例子：

- 可用：ts_backfill(vec_avg(mean_surprise_value_eps_quarterly16), 60) 跑通，模拟结果 SR≈0.72。季值标量字段先 vec_avg 取标量再回填，完全合法。

- 报错：带季节维度的多值字段（如 stddev_estimate_eps_annual12_3、stddev_four_weeks_prior_eps_annual12_3）直接进 ts_backfill，一批 6 个表达式全部 ERROR。这类字段是强 event，ts_backfill 拒收。

排查方法：收到报错后，把多字段表达式拆成单字段一式（一式只用单字段），逐个隔离定位毒字段；找到毒字段后换 vec_avg / vec_choose(nth=0) 等向量操作符先取标量，再看是否还拒收。数值型季值标量字段可以放心走 vec_avg → ts_backfill 的路径。

别因为一次报错就放弃整个事件数据方向——换合法的萃取路径后，这类字段往往还能出 SR 0.7+ 的信号。关键是把报错当成字段属性的提示，而不是当成思路的死刑。
- [code_template] `ts_backfill(vec_avg(mean_surprise_value_eps_quarterly16), 60)`
- [code_template] `vec_choose(nth=0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
