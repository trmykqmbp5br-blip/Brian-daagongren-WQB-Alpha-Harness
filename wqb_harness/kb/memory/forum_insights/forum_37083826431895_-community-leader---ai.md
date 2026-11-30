---
title: "【Community Leader -因子构造 💎】AI严选条件动量模版，点塔Sentiment"
type: forum_insight
permalink: memory/forum_insights/forum_37083826431895_-community-leader---ai
item_id: 37083826431895
votes: 0
tags: [forum, general]
---

# 【Community Leader -因子构造 💎】AI严选条件动量模版，点塔Sentiment

## Observations
- [summary] 在EUR点塔Sentiment的时候，我们尝试把
32668684211991
的
强大模版
交给AI学习，最后AI推荐了一个新的条件动量模版，使用下来发现可以提炼一个通用模版，适用多种情形。

因子模版：

`ts_mean(if_else(<condition>, returns, 0), <days>)`

这边condition可以是某种事件，或者正负数/正负力的对比关系。当然，如果condition取1，days取252，我们就回到最简单的动量情形。

因子逻辑：

截取某种“有效“时间区间内的股票回报做度量，未来的表现会惯性持续一段时间。

在EUR的Sentiment的情形，我们尝试了下面的组合方式，得到一些低pc的结果：

后续：

1. 可以再配合一些group_op()的操作，进一步提升alpha的表现

2. ts_mean和ts_sum可以比较进行，表现有时候会有些差异（包括NaN的不同处理）

3. condition可以多种多样，比如analyst的up/down的力对比，call/put的力对比，有待进一步挖掘
- [code_template] `ts_mean(if_else(<condition>, returns, 0), <days>)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
