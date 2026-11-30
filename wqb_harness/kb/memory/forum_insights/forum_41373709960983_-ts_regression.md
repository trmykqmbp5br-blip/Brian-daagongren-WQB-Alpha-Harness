---
title: "【经验分享】关于ts_regression算子在趋势因子中的应用与参数优化"
type: forum_insight
permalink: memory/forum_insights/forum_41373709960983_-ts_regression
item_id: 41373709960983
votes: 0
tags: [forum, general]
---

# 【经验分享】关于ts_regression算子在趋势因子中的应用与参数优化

## Observations
- [summary] 最近在研究趋势类因子时，发现ts_regression算子是一个被低估的宝藏。分享一下我的探索心得。

ts_regression(y, x, d, lag, rettype)这个算子可以计算y对x的时序回归系数，常用于捕捉两个变量之间的动态关系。最经典的用法是ts_regression(returns, volume, 22)——捕捉"量价关系"的变化。当回归系数为正且显著时，说明成交量对收益有正向预测力，可能是资金流入的信号。

但很多人忽略了rettype参数的作用：

rettype=0返回斜率（beta）

rettype=1返回截距（alpha）

rettype=2返回R²

rettype=3返回预测值

实践中我发现，rettype=2（R²）结合rettype=0（beta）可以构建一个"信号强度过滤器"。只有当R²超过某个阈值时，beta信号才被认为是可靠的。例如：if_else(greater(ts_regression(close, volume, 22, 0, 2), 0.3), ts_regression(close, volume, 22, 0, 0), 0)

参数优化建议：

d值选择：短期（5-22天）适合捕捉交易行为，长期（66-126天）适合捕捉基本面趋势

lag参数：建议设为0或1，过大的lag会引入噪音

中性化：由于不同行业的量价关系天然不同，强烈建议加group_neutralize(..., industry)

这个算子的降相关效果也不错，因为它捕捉的是"关系变化"而非"绝对值"，天然具备一定的正交性。希望对大家有帮助！
- [code_template] `ts_regression(y, x, d, lag, rettype)这个算子可以计算y对x的时序回归系数，常用于捕捉两个变量之间的动态关系。最经典的用法是ts_regression(returns, volume, 22)`
- [code_template] `if_else(greater(ts_regression(close, volume, 22, 0, 2), 0.3), ts_regression(close, volume, 22, 0, 0), 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
