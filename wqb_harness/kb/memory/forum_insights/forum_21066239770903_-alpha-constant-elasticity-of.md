---
title: "【Alpha灵感】Constant elasticity of variance model"
type: forum_insight
permalink: memory/forum_insights/forum_21066239770903_-alpha-constant-elasticity-of
item_id: 21066239770903
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】Constant elasticity of variance model

## Observations
- [summary] Paper: Estimation in the Constant Elasticity of Variance Model

Link:
http://www.actuaries.org/AFIR/colloquia/Tokyo/Chu_Yang_Yuen.pdf

恒定方差弹性 (CEV) 扩散过程可用于对普通股回报的异方差性进行建模。 在这个扩散过程中，波动性是股票价格的函数，涉及两个参数。 与 Black-Scholes 分析类似，CEV 模型可以获得看涨期权的均衡价格。 本文的目的是为 CEV 模型提出一种新的估计程序。 我们的方法的一个优点是对模型的弹性参数没有施加任何限制。 此外，不需要频繁调整参数估计。 仿真研究表明该方法适合实际应用。 以香港股票期权市场为例进行说明。 还讨论了该方法的各个方面。

在数学金融中，CEV 或恒定方差弹性模型是一种随机波动率模型，试图捕捉随机波动率和杠杆效应。 该模型被金融行业从业者广泛使用，特别是在股票和商品建模方面。 它由 John Cox 于 1975 年开发。[1]

CEV 模型描述了一个根据以下随机微分方程演化的过程：

其中S是现货价格，t是时间，μ是表征漂移的参数，σ和γ是其他参数，W是布朗运动。[2] 所以我们有[

`我意识到这个阿尔法的最初想法是一个非常简单的价格反转想法： -ts_delta(close,n)`

我将公式应用到 alpha 上。 我使用 ts_delta 函数作为导数，并且条件是常数 sigma 和 gamma 必须为正。 我面临的困难是我不知道如何将 W is a Brownian_motion 应用于 alpha。 希望得到老师和朋友们的解答

至于结果，我看到了一个明确的信号，但是收益太高，导致适应度低，使得alpha无法发送，并且prod_corr太高。 我在 trade_when 函数中添加了一些条件，以最大限度地减少营业额并获得更好的结果/

下一个问题是我是否可以找到更多 CEV 模型的变体，因为 prod corr 仍然很高，并且还无法提交 alpha。 希望得到老师和朋友们的解答。 谢谢
- [code_template] `ts_delta(close,n)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
