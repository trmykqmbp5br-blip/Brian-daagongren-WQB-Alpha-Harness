---
title: "使用rank_by_side改善2year_sharpe/ladder_sharpe"
type: forum_insight
permalink: memory/forum_insights/forum_42187744015767_-rank_by_side-2year_sharpe-lad
item_id: 42187744015767
votes: 0
tags: [forum, low_sharpe]
---

# 使用rank_by_side改善2year_sharpe/ladder_sharpe

## Observations
- [summary] rank_by_side
是我这个赛季新获得的操作符，AI回测时帮我用上了；把原本一个IS_ladder_sharpe有warning的RA变成了一个可以提交的RA.

原alpha x:

使用rank_by_side(x)后：

IS LADDER SHARPE从原来的0.28提升到2.44。原本一个不可以提交的RA就可以提交了~

rankbyside vs. rank vs. group_rank:

rank(x)：全市场一起排序。
不管原始值是正还是负，都会统一映射到 0-1。它会明显改变信号的多空结构。

group_rank(x, group)：组内排序。
比如按行业分别排序，每个行业内部映射到 0-1。它强调行业内相对强弱，会削弱行业暴露，但也会压缩原信号幅度。

rank_by_side(x)：正值和负值分开排序。
它先保留“正的一边”和“负的一边”，然后在多头侧、空头侧各自排序/缩放。它比 rank 更尊重原始多空方向，比 group_rank 更少引入行业
内相对化。

简单例子，假设 5 只股票原始信号是：

A: -10
B: -2
C:  0.5
D:  3
E:  20

rank(x) 大概会变成：

A: 0.0
B: 0.25
C: 0.5
D: 0.75
E: 1.0

问题是：B=-2 被变成了正的 0.25，C=0.5 也变成 0.5。原始“负值应偏空、正值应偏多”的结构被全局重排了。

group_rank(x, industry) 假设 A/B 在一个行业，C/D/E 在另一个行业：

A: 0.0
B: 1.0

C: 0.0
D: 0.5
E: 1.0

它解决的是行业内排序问题，但会让每个行业都产生自己的强弱排序。原始绝对水平和跨行业比较被削弱。

rank_by_side(x) 更接近：

A: -1.0
B: -0.5
C:  0.33
D:  0.67
E:  1.0

它保留负值还是负值、正值还是正值，只是在各自一边压缩极端值。所以 A 的 -10 不再极端大，E 的 20 也不再极端大。

rank_by_s
- [code_template] `group_rank(x, group)`
- [code_template] `group_rank(x, industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
