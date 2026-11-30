---
title: "总结: group_neutralize与Neutralization设置有啥区别?"
type: forum_insight
permalink: memory/forum_insights/forum_32984968897047_-group_neutralize-neutralizat
item_id: 32984968897047
votes: 0
tags: [forum, concentrated_weight]
---

# 总结: group_neutralize与Neutralization设置有啥区别?

## Observations
- [summary] 在使用BRAIN平台提交Alpha时，常常会遇到"Neutralization设置"（中性化设置）和
`group_neutralize`
操作符。对于新手顾问来说，理解这两者的区别及其等价场景非常重要。本文将为你详细解答。

一、两者有什么区别？

1.
Neutralization设置

当你提交Alpha后，平台会自动对你的表达式进行一系列操作。

其中，"Neutralization设置"是在所有操作的最后一步，对你的Alpha整体进行中性化处理，确保Alpha在多空方向上是中性的。

2.
group_neutralize操作符

`group_neutralize(x, group)`
和"Neutralization设置"本质上使用的是同一种中性化操作。

不同的是，
`group_neutralize`
可以在你的Alpha表达式中多次、灵活地使用，并且可以针对不同的分组（如行业、板块等）进行中性化。

需要注意的是，
`group_neutralize`
只会对表达式中的特定部分进行中性化，而不是对整个Alpha。

在
`group_neutralize`
之后，平台还会继续对你的表达式进行其他操作。

二、什么时候是等价的？

如果你在Alpha表达式中使用了
`group_neutralize(x, group)`
，那么在回测设置（Simulation Settings）中可以将"Neutralization"设为"None"，"Decay"设为0，"Truncation"设为0。

你可以在Alpha表达式中直接插入衰减（decay）或截断（truncation）操作符，然后再用
`group_neutralize`

这时，
`group_neutralize`
和"Neutralization设置"是等价的。

举例说明：

方案一：

Alpha表达式：
`ts_returns(close, 5)`

回测设置：Neutralization 选"industry"，Decay 设为0，Truncation 设为0

方案二：

Alpha表达式：
`group_neutralize(ts_returns(close, 5), industry)`

回测设置：Neutralization 选"None"，Decay 设为0，Truncation 设为0

这两种方案的效果是一样的。
- [code_template] `group_neutralize(x, group)`
- [code_template] `ts_returns(close, 5)`
- [code_template] `group_neutralize(ts_returns(close, 5), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
