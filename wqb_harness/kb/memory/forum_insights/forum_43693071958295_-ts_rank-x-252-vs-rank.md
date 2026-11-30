---
title: "【操作符讲解】ts_rank(x, 252) vs. rank(x)"
type: forum_insight
permalink: memory/forum_insights/forum_43693071958295_-ts_rank-x-252-vs-rank
item_id: 43693071958295
votes: 0
tags: [forum, general]
---

# 【操作符讲解】ts_rank(x, 252) vs. rank(x)

## Observations
- [summary] 刚开始做 Alpha 时，
`ts_rank(x, 252)`
和
`rank(x)`
很容易混淆。虽然都有 rank，但它们比较的对象完全不同。

`rank(x)`
是横截面比较，也就是在同一天把所有股票放在一起排名。比如今天有 A、B、C 三只股票，某个指标分别是 10、20、30，那么 C 的 rank 最高，A 最低。它回答的问题是：
这只股票今天和其他股票相比处在什么位置？

`ts_rank(x, 252)`
则是时间序列比较。它不关心其他股票，而是把某只股票今天的 x 和它自己过去 252 天的数据比较。比如 A 股票今天的指标是 10，但过去一年大部分时间都在 3～8，那么今天的 ts_rank 仍然可能很高。它回答的是：
这只股票现在和自己的历史相比处在什么位置？

所以两者虽然都叫 rank，研究思路其实不同。
`rank(x)`
更适合寻找股票之间的相对强弱，而
`ts_rank(x,252)`
更适合寻找某只股票自身的历史异常。

简单理解就是：
rank 是“和别人比”，ts_rank 是“和过去的自己比”。
- [code_template] `ts_rank(x, 252) vs. rank(x)`
- [code_template] `ts_rank(x, 252)`
- [code_template] `ts_rank(x,252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
