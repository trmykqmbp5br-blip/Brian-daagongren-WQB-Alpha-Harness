---
title: "如何使用generalized_rank这个操作符"
type: forum_insight
permalink: memory/forum_insights/forum_37245933395607_-generalized_rank
item_id: 37245933395607
votes: 0
tags: [forum, general]
---

# 如何使用generalized_rank这个操作符

## Observations
- [summary] 今天kunqi老师讲了一个模版使用了这个操作符，想着自己从来没用过这个就学习了一下这个op。这个op是用于计算横截面上的广义排名。基本用法为generalized_rank(operand, m=1)

其中

operand
: 要进行排名的表达式或操作符

m
(可选): 排名方法的参数，默认为 1

`m=1`
: 标准排名（1 到 N）

`m=0`
: 百分比排名（0 到 1）

`m=0.5`
: 中位数标准化排名

举个例子：
# 将开盘价在股票间进行排名，结果在 0 到 1 之间

# 按开盘价从低到高排名，最低为1，最高为N
generalized_rank(open, m=1)
generalized_rank(open, m=0)

还可以搭配更复杂的表达式

例如

generalized_rank(ts_op(ts_op,days),days), m=2)

今晚讲的太多还是得多多吸收
- [code_template] `ts_op(ts_op,days),days), m=2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
