---
title: "Cluster Alpha 与普通 Stock Alpha 的根本区别"
type: forum_insight
permalink: memory/forum_insights/forum_43638769842199_cluster-alpha-stock-alpha
item_id: 43638769842199
votes: 0
tags: [forum, general]
---

# Cluster Alpha 与普通 Stock Alpha 的根本区别

## Observations
- [summary] 普通 Stock Alpha 可以关注：

在同一个行业内部，哪家公司更好？

例如：

`group_rank(signal, industry)`

它实际上是在每个行业内部进行股票排序。

这种方法适合寻找：

行业内相对强的股票。

但它并不是 Cluster Alpha。

因为 Cluster Alpha 关注的是：

哪个行业整体更强？

因此：

`group_mean → rank`

和：

`group_rank`

实际上是在研究两个完全不同的问题。

可以简单理解为：

研究方式

核心问题

`group_rank`

行业内谁更强？

`group_mean + rank`

哪个行业更强？

`group_neutralize`

去掉行业因素后谁更强？

尤其需要注意：

`group_neutralize(signal, industry)`

会主动删除行业平均值。

换句话说，如果你的目标是构建 Cluster Alpha，那么行业 Neutralization 往往与目标相反，因为它直接消除了你想要捕捉的行业信息。
- [code_template] `group_rank(signal, industry)`
- [code_template] `group_neutralize(signal, industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
