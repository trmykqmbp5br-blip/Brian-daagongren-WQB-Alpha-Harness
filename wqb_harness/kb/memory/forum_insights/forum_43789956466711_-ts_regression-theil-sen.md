---
title: "趋势的三条腿：ts_regression、Theil-Sen 与多项式"
type: forum_insight
permalink: memory/forum_insights/forum_43789956466711_-ts_regression-theil-sen
item_id: 43789956466711
votes: 0
tags: [forum, general]
---

# 趋势的三条腿：ts_regression、Theil-Sen 与多项式

## Observations
- [summary] 趋势的三条腿：ts_regression、Theil-Sen 与多项式回归

判断"一个序列在往上还是往下"，平台给的工具不止一条回归：

`ts_regression(y, x, d)`
：普通最小二乘回归盒，
`rettype`
可以取斜率、截距、残差等多种输出。它是主力——斜率即趋势，残差即"去趋势后的余量"。

`ts_theilsen(y, x, d)`
：Theil-Sen 斜率估计器。它取所有点两两配对的中位数斜率，
对离群点极其稳健
——序列里混进一两个异常点，普通回归会被拖着走，Theil-Sen 基本不动。这是它在真实数据里最值钱的地方。

`ts_poly_regression(y, x, d, k)`
：多项式版本，返回
`y - E[y]`
，其中 E[y] 是 x 的高阶拟合。它的价值在于"抓弯曲"：有些关系不是直线，二阶项能捕捉加速/减速。

三条腿怎么选？稳健性、线性、曲率——Theil-Sen 负责稳，OLS 负责快和解释性，多项式负责弯。

一个组合式用法值得记下：用
`ts_regression`
的
残差
再去拟合另一个变量，等于把"既有的久期/趋势成分"剥离之后再看剩下来的部分有没有新信息。这就是文献里常说"正交化"的最朴素实现，先用时间维度做，再用组维度做（group 回归），就覆盖了最大的两个混杂源。
- [code_template] `ts_regression(y, x, d)`
- [code_template] `ts_theilsen(y, x, d)`
- [code_template] `ts_poly_regression(y, x, d, k)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
