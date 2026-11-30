---
title: "你会用 reduce 吗？SuperAlpha Combo 里最容易被忽略的操作符"
type: forum_insight
permalink: memory/forum_insights/forum_41038886141847_-reduce-superalpha-combo
item_id: 41038886141847
votes: 0
tags: [forum, self_correlation]
---

# 你会用 reduce 吗？SuperAlpha Combo 里最容易被忽略的操作符

## Observations
- [summary] 做 SuperAlpha 的时候，Selection 写得挺顺，一到 Combo 就卡壳——这情况应该不止我一个吧？

最近重新翻了 Learn 里的
SuperAlpha Operators
，发现
`reduce`
系列其实是 Combo 里非常关键、但很多人（包括之前的自己）完全没搞懂的一类操作符。

今天把学习笔记整理出来，看看有没有同样踩坑的朋友 👇

一句话总结

`reduce`
是
SuperAlpha Combo 专用
的降维操作符：把 2D/3D 矩阵在最后一个维度上压缩，常用于
`self_corr`
之后做 Alpha 权重分配。

⚠️
只能用在 Combo，不能用在 Selection！

为什么 Combo 需要它？

Combo 里选中的 Alpha 数据形状是
`(A × D × I)`
：

A = Alpha 数量

D = 天数

I = 股票数

有些操作会「升维」，比如
`self_corr`
：

输入：
`(D × N)`

输出：
`(D × N × N)`
— 每个 Alpha 和其他 Alpha 的相关性矩阵

这时候就需要
`reduce`
，把高维结果压成每个 Alpha 一个数，才能用来算权重。

官方经典示例（建议收藏）

Learn →
Combo Expression
里这个例子一定要会：

stats = generate_stats(alpha);

innerCorr = self_corr(stats.returns, 500);

ic = if_else(innerCorr == 1.0, nan, innerCorr);

maxCorr = reduce_max(ic);

1 - maxCorr

逻辑：

提取
- [code_template] `if_else(innerCorr == 1.0, nan, innerCorr)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
