---
title: "vector_neut 正交化不是免费的：从 turnover 0.036→1.14 的真实案例谈「残差交易」的代价"
type: forum_insight
permalink: memory/forum_insights/forum_43487887034391_vector_neut-turnover
item_id: 43487887034391
votes: 0
tags: [forum, high_turnover, low_sharpe, self_correlation]
---

# vector_neut 正交化不是免费的：从 turnover 0.036→1.14 的真实案例谈「残差交易」的代价

## Observations
- [summary] 写这个帖子的动机来自一次真实回测：GBR/D1 上一个围绕 snt7_views 的表达式用 vector_neut 做正交化后，turnover 从 0.036 飙到 1.14，HIGH_TURNOVER 直接 FAIL。复盘之后我发现问题不在算子本身，而在「对什么做正交、用谁的残差去交易」这两件事上。
1. 正交化的用途边界
vector_neut(x, y) 是把 x 中与 y 线性相关的部分去掉，用残差当信号。它在两类场景里有用：一是 x 与 y 高度共线、不剥掉会重复暴露同一风险；二是想让信号"干净"到只保留增量信息。但前提是 y 与 x 的相关结构稳定。舆情/情绪这类字段的日频相关噪声很大，正交后残差被高频抖动主导，换手就会爆炸——我看到的正是这个现象。
2. 换手 vs 信息量的权衡
用残差交易意味着每天在两组信号的差异上建仓，差异越小、越不稳定，换手越高。实测里正交化把 Sharpe 从 0.23 拖到 0.07 甚至为负，说明残差里几乎没有独立于参考因子的可交易信息。换句话说：
当两个信号高度相关时，正交化是在"创造交易"而不是"发现交易"。
3. 什么情况下值得试
如果 y 是一个成熟、低换手的参考因子（比如行业中性收益、规模因子），而 x 是你要检验的新因子，正交化后的增量贡献才可能具有独立价值。判断标准：正交前后对比 turnover 是否失控、残差信号逐年 Sharpe 是否还站得住。我现在的经验法则——正交化后如果换手比原始信号高 5 倍以上，基本可以判定没有增量价值，直接放弃这条路线。
欢迎补充你们在 vector_neut / group_neutralize 上的实测经验。
- [code_template] `vector_neut(x, y)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
