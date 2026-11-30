---
title: "【经验分享】Python Alpha 模式下的算子探索：ts_regression"
type: forum_insight
permalink: memory/forum_insights/forum_43504234527639_-python-alpha-ts_r
item_id: 43504234527639
votes: 0
tags: [forum, low_sharpe]
---

# 【经验分享】Python Alpha 模式下的算子探索：ts_regression

## Observations
- [summary] 一、为什么写这篇

模板（ts_regression + ts_zscore）在社区流传很广，但讨论基本停在 Fast Expression 层面。我们最近把它整体搬进 Python Alpha 模式重做了一遍——不是翻译，而是逐条验证算子的语义。

有三件事值得单独写一篇：

ts_regression 的完整规格在逐算子端点，不在 get_operators 里；

rank 在 Python 里有个顺序陷阱，写反了会静默损失保真度，而且
用 Sharpe 看不出来
；

Python 模式的回测耗时和 FE 完全不是一个量级。

这篇也记录了没做成的部分。

二、先把 ts_regression 的规格钉死

先说一个我们踩了三次的坑：
get_operators 返回的 description 只有一句话
，rettype 表、参数区别、公式全都不在里面。完整规格在逐算子端点：

`GET https://api.worldquantbrain.com/operators/ts_regression`

官方签名：ts_regression(y, x, d, lag = 0, rettype = 0)

rettype

官方 return value

含义

0（默认）

Error Term

残差

1

y-intercept (α)

截距

2

slope (β)

斜率

3

y-estimate

预测值

4

Sum of Squares of Error (SSE)

误差平方和

5

Sum of Squares of Total (SST)

总平方和

6

R-Square

判定系数

7

Mean Square Error (MSE)

均方误差

8

Standard Error of β

β 标准误

9

Standard Error of α

α 标准误

两条容易看漏的实现细节（官方原文）：

"All summations are over day index, using only valid tuples" 与 "'n' (may differ from d) is a number of valid (x, y) tuples used for calculation" ——
逐对剔除 NaN，有效样本 n 可能远小于窗口 d
。这和"整窗口全有效才算"是两回事，自己实现时很容易写成后者。

"lag ... to calculate lagged regression parameters instead" —— lag 是
只平移 x
，y 用当期。

说人话：rettype=0 给你的是"今天这只股票的收益，减去它按过去 252 天与某个变量所建立的历史关系、本应'应有'的那部分收益"——剥离掉跟随效应之后的残余。

顺带一个同类收获：ts_zscore 的窗
- [code_template] `ts_regression(y, x, d, lag = 0, rettype = 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
