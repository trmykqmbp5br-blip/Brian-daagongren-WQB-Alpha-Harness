---
title: "[研究主题] SuperAlpha Combo：用 reduce 系列把 self_corr 压成 Alpha 权重"
type: forum_insight
permalink: memory/forum_insights/forum_43459659927959_-superalpha-combo-reduce
item_id: 43459659927959
votes: 0
tags: [forum, general]
---

# [研究主题] SuperAlpha Combo：用 reduce 系列把 self_corr 压成 Alpha 权重

## Observations
- [summary] 在 SuperAlpha 的
Combo Expression
里，
`reduce_*`
是专用降维算子：把 (D×N) 或 (D×N×N) 在
最后一个维度
上压缩，常和
`self_corr`
/
`generate_stats`
一起用，给每个入选 Alpha 生成日度权重。官方附录：
reduce 系列只在 Combo 可用，Selection 不可用

1. Combo 在算什么

Combo 输出每个选中 Alpha、每一天的权重，形状约 (D × A)，再按权重合成 SuperAlpha。
`alpha`
约 (A × D × I)；
`generate_stats(alpha)`
约 (S × D × A)。

2. reduce 维度规则

输入形状

输出形状

含义

(D x N)

(D x 1)

把一列 Alpha 统计压成标量

(D x N x N)

(D x N x 1)

把相关矩阵每行压成每个 Alpha 一个值

因此
`self_corr`
得到 Alpha×Alpha 相关立方体后，必须用
`reduce_max`
/
`reduce_avg`
等把「对他相关向量」压成每个 Alpha 一个标量。

3. reduce 家族速查（COMBO only）

算子

作用

常用场景

reduce_max / reduce_min

最大 / 最小

官方 1-maxCorr 多样性惩罚

reduce_avg

非 NaN 均值

更平滑的相关惩罚

reduce_sum / reduce_norm

求和 / 绝对值之和

聚合强度

reduce_percentage

分位数（默认中位数）

抗极端相关

reduce_stddev / reduce_ir

标准差 / IR

波动或信息比

reduce_count

> threshold 的个数

高相关邻居计数惩罚

reduce_choose

取第 nth 个元素

定点取样

range / skew / kurt / powersum

极差 / 偏度 / 峰度 / 幂和

分布特征

4. 官方例子

表达式意图

写法要点

等权基线

combo = 1

IR 加权

generate_stats → ts_ir(stats.returns, 250)

最大相关反向加权

self_corr(5
- [code_template] `ts_ir(stats.returns, 250)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
