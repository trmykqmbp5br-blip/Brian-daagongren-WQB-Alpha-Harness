---
title: "如何解决Sub-universe Sharpe问题"
type: forum_insight
permalink: memory/forum_insights/forum_37112572301463_-sub-universe-sharpe
item_id: 37112572301463
votes: 0
tags: [forum, low_fitness, low_sharpe, low_sub_universe_sharpe]
---

# 如何解决Sub-universe Sharpe问题

## Observations
- [summary] 大哥们，下手上线了，^_^

遇到过这么一个问题，尝试了更换neu，fitness还是没提升的效果，各位有哪些建议么，谢谢！

表达式：signed_power(group_rank(ts_max(ts_max(imb5_score, 22), 22),bucket(rank(cap),range='0,1,0.1')),2)

报错信息：

Sharpe
of
1.17
is below cutoff of
1.58

Fitness
of
0.68
is below cutoff of
1

Sub-universe Sharpe
of
0.4
is below cutoff of
0.51

IS ladder Sharpe
of
1.23
is below cutoff of
1.58
for ladder year
3
:
1/20/2023
…
1/21/2020

‌
`ts_max(imb5_score, 22)`
‌

计算
`imb5_score`
列的22周期最大值。

作用：平滑数据，减少短期波动。

‌
`ts_max(..., 22)`
‌

再次计算上一步结果的22周期最大值。

作用：进一步平滑，增强趋势识别。

‌
`rank(cap)`
‌

计算
`cap`
列的排名。

默认按降序排列（值越大排名越靠前）。

排名规则：相同值共享排名，后续值跳过（如1,2,2,4）。

‌
`bucket(..., range='0,1`
- [code_template] `signed_power(group_rank(ts_max(ts_max(imb5_score, 22), 22),bucket(rank(cap),range='0,1,0.1')),2)`
- [code_template] `ts_max(imb5_score, 22)`
- [code_template] `ts_max(..., 22)`
- [code_template] `rank(cap)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
