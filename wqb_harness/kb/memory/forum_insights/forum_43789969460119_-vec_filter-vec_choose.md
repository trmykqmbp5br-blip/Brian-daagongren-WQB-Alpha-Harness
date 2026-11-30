---
title: "向量不是黑箱：vec_filter、vec_choose 与清理"
type: forum_insight
permalink: memory/forum_insights/forum_43789969460119_-vec_filter-vec_choose
item_id: 43789969460119
votes: 0
tags: [forum, general]
---

# 向量不是黑箱：vec_filter、vec_choose 与清理

## Observations
- [summary] 向量不是黑箱：vec_filter、vec_choose 与清理

如果说上一篇是"把向量压成标量"，这一篇是"在压之前先修一修向量"。向量字段的脏数据往往藏在内部元素里，而平台给了很直白的零件：

`vec_filter(vec, value)`
：按值过滤元素，比如
`vec_filter(x, value="nan 0")`
把 NaN 和 0 一并剔除。注意输出的仍是向量——"先筛掉垃圾再汇总"的顺序很重要。

`vec_choose(vec, nth=k)`
：取第 k 个元素（从 0 起）。当向量内部有明确顺序（比如按分位数、按到期日排列）时，这不只是取数，而是"挑一个口径"。

`vec_norm(x)`
：所有绝对值之和，是一个天然的正则化分母——用
`vec_sum`
做占比前，先
`vec_norm`
看清量级。

`vec_count`
与
`vec_stddev`
等等，也常被用来做"质量检查"：元素太少、标准差为零……都提示这条向量可能没传干净。

一个典型的工作流可以是这样：
`vec_filter`
去掉缺失 →
`vec_count`
确认剩余有效元素个数 → 满足最低个数要求后再
`vec_avg`
或
`vec_sum`
汇总。每一步都是可审计的。

再提醒一次"语义"问题：
`vec_choose`
的 k 是有顺序含义的，换一条数据源或换一个时点，顺序可能重排，用硬编码的 k 要定期校验；更稳妥的是先按某个键把向量"排好序的前提"想清楚，再取第 k 个。
- [code_template] `vec_filter(vec, value)`
- [code_template] `vec_filter(x, value="nan 0")`
- [code_template] `vec_choose(vec, nth=k)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
