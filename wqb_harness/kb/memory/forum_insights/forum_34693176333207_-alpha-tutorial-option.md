---
title: "【Alpha灵感】受tutorial启发，入门option初步实现的第一个Alpha因子的思路历程"
type: forum_insight
permalink: memory/forum_insights/forum_34693176333207_-alpha-tutorial-option
item_id: 34693176333207
votes: 0
tags: [forum, high_turnover, low_fitness]
---

# 【Alpha灵感】受tutorial启发，入门option初步实现的第一个Alpha因子的思路历程

## Observations
- [summary] # 概述

受tutorial的option篇的alpha idea启发,在深入了解期权市场中的概念和对“结论规律”的思考，得出基于流动性和隐含波动率差异率关系的常态结论，并主要围绕（对高流动性+高隐含波动率差异率的股票做多）的思想，来构造优化alpha，记录了思考，逐步完善和优化因子的过程。

# 前言

为方便审核大佬快速审核，在前面我主要展示了从idea到表达式的构建过程。更多细节说明我放在了文末的
补充章节
。一方面方便不熟悉的朋友熟悉概念，一方面其中也包含了我推理的依据和思考过程。由于很多概念和规律我也是刚了解和学习，解释仅供参考，如有不准确之处，也欢迎各位量友批评指正。

# alpha idea1

在tutorial中，有这么一个初步的idea

若出现  Implied_Volatility_call > Implied_Volatility_put的情况，可能是因为市场预期该股票在短期内会有大幅波动，而这种波动更可能向上。因此这时适合做多。
（文末补充章节有更多细节补充）
故 使用隐含波动率IV的差来构造alpha，是最初的idea。

最初的alpha:

`iv_difference =Implied_Volatility_call - Implied_Volatility_put`

# 逐步优化

## 相对化

由于alpha1计算的差是绝对值，各个股票量纲不一致，我们需要对其进行相对化。为什么要相对化？举个例子，原本1元的商品，今天上涨了1元，和原本1000元的商品，上涨了1元。前者增长率为100%，而后者的增长率却只有0.1%。但涨的绝对值都是1，因此绝对值没法体现这种涨幅的差异。而涨幅本身，就是一种相对化，能无视数据量级，更直接体现差异的程度。

`iv_difference =  (Implied_Volatility_call - Implied_Volatility_put )/ Implied_Volatility_put`

## 同组竞技，寻找优质选手

**高波动率股票的期权**
通常具有更高的 IV，它们的 IV 差异也可能更大。而低波动率的股票期权，IV的差异天然就更低。为了在iv_difference的比较下更公平，我们需要分组来竞技；

而为了找到比平均水平更高的股票，我们需要根据分组中性化。中性化会使得各个股票的alpha值减去组内平均值，因此中性化后若某股票的alpha值仍为正数，则说明它的IV差比平均水平要高。

## 根据历史波动率分组，并中性化

`iv_difference = (implied_volatility_call_30 - implied_volatility_put_30) / implied_volatility_put_30 ; my_group = bucket(rank(historical_volatility_30), range="0.2,1.0,0.2"); alpha3 = group_neutralize(iv_difference, my_group)`

此时回测结果依旧没法通过测试，turnover有100%多。后来我修改settings中的decay为4，turnover降低后也还是有 57%左右，并且fitness也没有达标。

## 假设缺陷

回头分析一下，当iv差异率大的股票，真的全都符合我们之前的假设吗？即可能是大家普遍看好当前股票未来会大涨，因此导致CALL的价格
- [code_template] `bucket(rank(historical_volatility_30), range="0.2,1.0,0.2")`
- [code_template] `group_neutralize(iv_difference, my_group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
