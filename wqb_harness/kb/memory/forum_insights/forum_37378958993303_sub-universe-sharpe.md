---
title: "Sub-universe Sharpe优化"
type: forum_insight
permalink: memory/forum_insights/forum_37378958993303_sub-universe-sharpe
item_id: 37378958993303
votes: 0
tags: [forum, low_fitness, low_sharpe, low_sub_universe_sharpe]
---

# Sub-universe Sharpe优化

## Observations
- [summary] 新手，记录一次手搓alpha,遇到Sub-universe Sharpe问题的优化过程，各位道友有好的建议请不吝提出宝贵的意见。

原始alpha如下：

回测如下：

sharp、fitness满足提交条件，只有sub-universe sharpe离目标值还有较小的差距，值得尝试优化下。

从中文论坛搜索Sub-universe Sharpe优化的帖子还比较多，从如下两种方案尝试：

1、增加中性化，增加group_neutralize设置

回测全部通过

2、加入if_else,引入cap字段排名，减少低市值公司的影响

调整后sharpe 、fitness均存在不同程度下降，回测后问题更突出

于是在这个版本的基础上，持续调低rank(cap)的区间范围，调整到

(rank(cap) > 0.01时，回测数据基本和原始alpha水平保持一致，如下：

比较方案1，方案2存在is ladder shapre问题。最终使用方案一提交。
- [code_template] `rank(cap)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
