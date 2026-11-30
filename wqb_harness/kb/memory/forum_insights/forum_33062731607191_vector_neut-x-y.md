---
title: "vector_neut(x, y) 操作符详解"
type: forum_insight
permalink: memory/forum_insights/forum_33062731607191_vector_neut-x-y
item_id: 33062731607191
votes: 0
tags: [forum, self_correlation]
---

# vector_neut(x, y) 操作符详解

## Observations
- [summary] `vector_neut`
是 WorldQuant Brain 平台中用于
向量化中性化
的高级操作符，它通过回归分析实现因子与指定风险变量的正交化处理。

核心功能

`vector_neut(x, y)`
执行以下操作：

线性回归
：建立
`x ~ y`
的回归模型

残差提取
：返回回归残差作为中性化后的因子值

向量化处理
：支持多变量同时中性化（当
`y`
为矩阵时）

参数说明

参数

类型

说明

`x`

数值向量/矩阵

需要中性化的原始因子

`y`

数值向量/矩阵

需要剔除的风险暴露变量

使用场景

1. 行业+市值双重中性化

`# 同时中性化行业和市值影响 neut_factor = vector_neut ( raw_factor , [ industry_dummies , market_cap ] )`

2. 多因子风险剥离

`# 从因子中剔除多风险源影响 pure_alpha = vector_next ( alpha ,`
- [code_template] `vector_neut(x, y)`
- [code_template] `vector_neut ( raw_factor , [ industry_dummies , market_cap ] )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
