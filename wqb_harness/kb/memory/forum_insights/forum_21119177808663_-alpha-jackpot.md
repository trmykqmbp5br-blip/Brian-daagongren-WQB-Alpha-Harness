---
title: "【Alpha灵感】JACKPOT因子"
type: forum_insight
permalink: memory/forum_insights/forum_21119177808663_-alpha-jackpot
item_id: 21119177808663
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】JACKPOT因子

## Observations
- [summary] 论文标题：Death and jackpot: Why do individual investors hold overpriced stocks?,

引用出处：

Conrad, Jennifer, Nishad Kapadia, and Yuhang Xing, 2014, Death and jackpot: Why do individual investors hold overpriced stocks?, Journal of Financial Economics 113, 455–475.

核心idea：

"Jackpot"是一个特定的指标或条件，用来描述一家公司在连续12个月（从t+1到t+12月）的复合回报率达到或超过100%时。如果满足这个条件，那么"jackpot"的值为1，否则为0。

对于在接下来的12个月内退市的公司，如果没有完整的12个月数据，那么会使用可用的月份数据来计算回报率，并且会对任何在CRSP（中心研究共享计划）上报告的退市回报进行调整。这意味着，尽管公司可能没有完成整个12个月的运营或因为退市而提前结束，但它们的回报率仍然可以根据实际运营的月份来评估，并根据其退市时的回报进行相应的调整。

简而言之，"jackpot"是一个用于衡量公司在特定时间内是否实现极高回报率的指标，反映了公司在该期间的财务表现是否异常突出。

关于数据：

我目前可以找到最有价值的信息是针对于US stock market，非小范围eg.TOP200.

核心alpha expression:

我觉得本文最大的创新性就是提出了一个异常衡量指标叫Jackpot。根据其定义，转换为brain fast expression有：

// 计算过去12个月的连续复合回报率

compound_return = power(1 + returns, 12) - 1;

// 判断是否达到100%的回报率，是则为1，否则为0

jackpot_indicator = if_else(compound_return >= 1, 1, 0);

绩效：

上面的indicator用在哪里/与谁结合给了模板挖掘很大的空间，这里我跳出了文献的研究范围，为了简单，研究了与RETURN结合的效果，需要调参以通过corr检验，并且成功找到一个可以提交的alpha：

这里是提交了alpha后的截图，所以corr肯定过不了了
- [code_template] `if_else(compound_return >= 1, 1, 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
