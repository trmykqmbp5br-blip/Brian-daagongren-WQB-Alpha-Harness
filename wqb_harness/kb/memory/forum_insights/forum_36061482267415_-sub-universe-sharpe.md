---
title: "优化Sub-universe Sharpe的一个方法"
type: forum_insight
permalink: memory/forum_insights/forum_36061482267415_-sub-universe-sharpe
item_id: 36061482267415
votes: 0
tags: [forum, low_fitness, low_sharpe, low_sub_universe_sharpe]
---

# 优化Sub-universe Sharpe的一个方法

## Observations
- [summary] 我们在回测完去筛选Alpha的过程中经常会遇到明明Sharpe、fitness等指标都很不错，但偏偏Sub-universe Sharpe筑起了一道不可逾越的鸿沟，关上了提交的大门。那么如何对其进行优化，使得其成为可以提交的Alpha，今天和大家分享一个方法。

论坛上已经有很多小伙伴对于Sub-universe Sharpe是什么给出了详尽的解释，这里不多做赘述，仅分享我自己的经历。

首先，是在流动性不那么高的市场上simulate同样的alpha，很多时候alpha会直接没有信号，这种现象说明什么呢？推测可能并不是TOP3000中流动性不高的股票起到主要作用，可能是这个alpha做了较多的TOP1000 ~ TOP3000的股票，所以对应的方法是将低市值的股票排除出去，可以用if_else函数和rank(cap)来实现这个结果。

例如，if_else(rank(cap) > 0.3, alpha, 0)

然而，实践中发现，虽然不在有Sub-universe Sharpe of xx is below cutoff of xx的报错，但Sharpe和fitness会大大降低，可见这些小市值股票也起到一定的作用，那么如何改进这一情况呢？考虑到Sub-universe Sharpe是衡量流动性小的次级股票池的盈利能力，那么我们可以通过找一些衡量流动性的指标并结合市值联合筛选，比如现金比率就可以用于衡量企业流动性，那么公式可以变成：

if_else(and(rank(mdl219_1_cashratio) < 0.9, rank(cap) > 0.15), alpha, 0)。

小伙伴们也可以考虑其他的衡量流动性的指标。

通过这两个约束条件，我成功实践，将一个原来不能提交的alpha变成达到标准的alpha，但同时我也有疑惑，这样是否会过拟合呢？评论区欢迎大佬进行评价。
- [code_template] `if_else(rank(cap) > 0.3, alpha, 0)`
- [code_template] `if_else(and(rank(mdl219_1_cashratio) < 0.9, rank(cap) > 0.15), alpha, 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
