---
title: "如何使用signed_power(x, y)这个操作符？"
type: forum_insight
permalink: memory/forum_insights/forum_33120622727831_-signed_power-x-y
item_id: 33120622727831
votes: 0
tags: [forum, general]
---

# 如何使用signed_power(x, y)这个操作符？

## Observations
- [summary] `signed_power(x, y)`
是WorldQuant Brain平台中的一个数学操作符，用于计算带符号的幂运算。以下是它的详细使用方法：

函数签名

`signed_power ( x , y )`

功能描述

这个操作符执行以下计算：

保留x的原始符号

计算x绝对值的y次幂

结果保持原始x的符号

数学表达式为：
`sign(x) * (abs(x)^y)`

参数说明

`x`
: 输入值/序列（可以是因子、价格数据或其他数值）

`y`
: 幂指数（可以是固定值或另一个序列）

使用示例

示例1：基本用法

`# 计算close价格的平方但保留原始符号 result = signed_power ( close , 2 )`

示例2：在alpha表达式中使用
- [code_template] `signed_power(x, y)`
- [code_template] `signed_power ( x , y )`
- [code_template] `signed_power ( close , 2 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
