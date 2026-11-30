---
title: "我为什么在 ASI / IND 里反复用 group_rank：先决定和谁比，再讨论信号强不强"
type: forum_insight
permalink: memory/forum_insights/forum_43513571803799_-asi-ind-group_rank
item_id: 43513571803799
votes: 0
tags: [forum, general]
---

# 我为什么在 ASI / IND 里反复用 group_rank：先决定和谁比，再讨论信号强不强

## Observations
- [summary] 前面分享了几条 ASI 和 IND 的 Alpha，用的数据不一样，但有一个操作符反复出现：

`group_rank(x, industry)`

有些版本用
`industry`
，有些用
`sector`
。这次我想单独聊聊它。

我用它，主要是为了把“这家公司的数值高不高”，改成“它在同类公司里是否突出”。

这两个问题看起来差不多，实际可能得到完全不同的股票排序。

一、它最直接的好处：不让行业整体水平替个股作答

`group_rank(x, industry)`
会在每个行业内部，按照输入值给股票排名，输出介于0和1之间的相对分数。输入值越大，排名越靠近高端。这里的“排名高”只是数值顺序，不自动代表未来收益更高。

举一个我自己构造的例子。假设某个指标越高，越符合当前的研究假设：

`行业甲：4、5、6
行业乙：15、16、17`

直接做全市场排序，行业乙的三家公司会全部排在行业甲前面。

但这个结果里，有多少是公司之间的差异，又有多少只是两个行业的指标基准不同？

换成行业内排名，问题就变了：行业甲里，6对应的公司最靠前；行业乙里，17对应的公司最靠前。
行业甲不再因为整体数值偏低，就从一开始失去被选中的机会。

用一个简化的表达来理解：

假如同一个行业的所有公司都增加相同的数值，行业内部的顺序不会因此改变。

我看重的就是这一点：
- [code_template] `group_rank(x, industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
