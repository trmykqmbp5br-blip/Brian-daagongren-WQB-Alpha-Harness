---
title: "用vector_neut复现regression_neut功能"
type: forum_insight
permalink: memory/forum_insights/forum_30350366939799_-vector_neut-regression_neut
item_id: 30350366939799
votes: 0
tags: [forum, self_correlation]
---

# 用vector_neut复现regression_neut功能

## Observations
- [summary] 目的

在没有 regression_neut(Y, X) 使用权限的情况下如何利用可用操作符实现同样的功能

方法

vector_neut(Y, X) 和 regression_neut(Y, X) 在
中心化数据
的情况下是等价的，但在未中心化的数据上会因为截距 a 的存在而产生差异。

要完全复现 regression_neut(Y, X) 的功能，要确保数据中心化，或者手动计算截距 a 和斜率 b，然后构造输出。

不同点及数学等价性分析

计算方式：

regression_neut(Y, X)
：

使用最小二乘回归（Ordinary Least Squares, OLS）来拟合 Y = a + b * X。

这里的 a 和 b 是通过最小化残差平方和得到的

拟合值是 a + b * X，残差是 Y - (a + b * X)。

vector_neut(x, y)
：

使用向量投影来计算 x 在 y 上的线性分量。

投影公式为 proj_y(x) = (x · y / y · y) * y。

输出 x* = x - proj_y(x)。

截距的处理：

regression_neut 显式地计算了截距 a，并在拟合值中使用它：a + b * X。

vector_neut 的投影方法隐含地假设数据已经被中心化（即均值为 0）。如果 x 和 y 没有中心化，vector_neut 的投影不会包含截距项，相当于强制通过原点的回归（即 a = 0 的情况）。

数学等价性：

如果 X 和 Y 已经被中心化（即 Mean(X) = 0, Mean(Y) = 0），那么 vector_neut(Y, X) 和 regression_neut(Y, X) 的结果是等价的。因为在中心化后，回归的截距 a 会变成 0，此时回归方程简化为 Y = b * X，而 vector_neut 的投影也等价于这种无截距的回归。

如果 X 和 Y 没有中心化，regression_neut 会计算非零的 a，而 vector_neut 不会考虑截距，导致两者结果不同。

最终方案

综合分析，
中心化后使用 vector_neut
是可行的方案，因为：

vector_neut 已经非常接近 regression_neut 的功能，唯一的差异是截距 a 的处理。

通过中心化 X 和 Y，我们可以消除截距的影响，使 vector_neut 的结果等价于 regression_neut。

最终表达式

vector_neut(normalize(Y, useStd = false, limit = 0.0), normalize(X, useStd = false, limit = 0.0))

看到有不少刚刚成为顾问但还没有regression_neut权限的新人都在问，所以发一下，希望有所帮助。
- [code_template] `vector_neut(Y, X) 和 regression_neut(Y, X)`
- [code_template] `vector_neut(x, y)`
- [code_template] `vector_neut(normalize(Y, useStd = false, limit = 0.0), normalize(X, useStd = false, limit = 0.0))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
