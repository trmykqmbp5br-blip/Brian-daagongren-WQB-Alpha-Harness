---
title: "【Alpha Idea】FCF/Book 什么时候才有意义？从负账面权益到财报信息生命周期"
type: forum_insight
permalink: memory/forum_insights/forum_43212738136855_-alpha-idea-fcf-book
item_id: 43212738136855
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# 【Alpha Idea】FCF/Book 什么时候才有意义？从负账面权益到财报信息生命周期

## Observations
- [summary] 我在研究
`fundamental17`
时，发现自由现金流相对账面权益这一类信号表现很好。最初的逻辑也很直接：如果一家公司相对于普通股股东投入的账面资本，可以持续产生更多自由现金流，那么它的现金创造能力可能更强。

最开始测试的是：

`signed_power(
rank(fnd17_rhsfcfmtt / fnd17_spvbq),
1.5
)`

其中：

`fnd17_rhsfcfmtt`
：Free Cash Flow per share，TTM

`fnd17_spvbq`
：Book Value (Common Equity) per share，最近季度

这个版本的 Sharpe 为
2.42
，Fitness 为
1.83
，Turnover 只有
2.09%

信号本身很强，但后续检查发现它和生产池里的已有信号比较接近。于是后面的研究没有继续围绕“怎么再提高一点 Sharpe”展开，而是回头看这个比率本身有没有什么被忽略的问题。

最后主要落在两个问题上：

`FCF / Book`
在所有公司上是否都有同样的经济含义？

一份已经公布很久的基本面数据，是否应该和刚刚更新的数据一样参与当天的排序？

1. 核心 Idea

1.1 先看 FCF/Book 本身

我最开始也测试过其他比较标准的 FCF profitability 表达。

例如，把 Book Equity 换成 Total Capital 或 Total Assets 后，样本内指标还能继续提高：

构造

Sharpe

Prod Corr

TTM FCF / Book

2.41 左右

0.7981

TTM FCF / Total Capital

2.55

0.8518

TTM FCF / Assets

2.63

0.8882

也就是说，越接近标准的 cash profitability 表达，Sharpe 虽然更高，Prod Correlation 也更高。

因此我重新回到
`FCF / Book`
本身。

1.2 负账面权益让我重新检查这个比率的定义

`FCF / Book Equity`
有一个比较明显但很容易直接略过的问题：Book Equity 可以是负数。

当 Book Equity 为正时：

`FCF / Book Equity`

可以理解成每单位普通股账面资本对应的自由现金流。

但如果 Book Equity 为负，同一个除法虽然数学上仍然成立，经济解释已经发生变化。

所以我先单独测试正账面权益：

`signed_power(
rank(
if_else(
fnd17_spvbq > 0,
fnd17_rhsfcfmtt / fnd17_spvbq,
nan
)
),
1.5
)`

结果：

指标

Positive Book only
- [code_template] `rank(fnd17_rhsfcfmtt / fnd17_spvbq)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
