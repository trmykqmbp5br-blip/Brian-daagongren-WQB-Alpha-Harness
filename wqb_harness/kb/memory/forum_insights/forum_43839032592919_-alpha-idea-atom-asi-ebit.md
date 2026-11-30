---
title: "【Alpha Idea｜ATOM】ASI EBIT 单字段：刚到高位，和在高位待了半年，应该同分吗？"
type: forum_insight
permalink: memory/forum_insights/forum_43839032592919_-alpha-idea-atom-asi-ebit
item_id: 43839032592919
votes: 0
tags: [forum, low_margin]
---

# 【Alpha Idea｜ATOM】ASI EBIT 单字段：刚到高位，和在高位待了半年，应该同分吗？

## Observations
- [summary] 这次分享一条 ASI 的 ATOM 单字段 Alpha。

我没有先找第二个字段做组合，而是先从 EBIT 这个字段本身出发，想清楚一个比较具体的问题：

两家公司的 EBIT 当前都处在自身历史高位，一家是刚刚升上来，另一家已经在高位维持了一段时间，它们应该拿到相同的分数吗？

我这次给出的答案是：不完全一样。

先用时序排名判断 EBIT 当前处于自身历史什么位置，再用一段线性衰减观察这种高排名有没有持续下来。相比只看最新一期数值，这条结构更偏向“持续处于自身历史高位”的公司。

本次表达式：

`ts_decay_linear(
ts_rank(ebit, 252),
120
)`

字段
`ebit`
来自 Fundamental Point in Time Data，页面定义为
Normalized Earnings before Interest and Taxes
，也就是标准化的息税前利润，类型为 Matrix。它不是 EBIT Margin，也不是 EBIT 增长率。

当前 IS 结果：

一、为什么不直接对 EBIT 做横截面排名？

最简单的版本当然可以写成：

`rank(ebit)`

但这样首先比较的是不同公司的 EBIT 数值。

在 ASI 里，公司规模、币种、行业结构和会计口径都可能不同。绝对 EBIT 较高，很多时候首先说明公司体量较大，不一定
- [code_template] `ts_rank(ebit, 252)`
- [code_template] `rank(ebit)`
- [code_template] `ts_rank(ebit,252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_MARGIN]]
