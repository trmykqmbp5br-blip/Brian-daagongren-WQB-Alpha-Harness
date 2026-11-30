---
title: "sigmoid与signed_power如何结合使用"
type: forum_insight
permalink: memory/forum_insights/forum_38689105671319_sigmoid-signed_power
item_id: 38689105671319
votes: 0
tags: [forum, general]
---

# sigmoid与signed_power如何结合使用

## Observations
- [summary] 在WorldQuant的Alpha因子设计环境中，
`sigmoid`
和
`signed_power`
都是非常常用的
非线性变换函数
。它们虽然都能处理极端值，但机制不同，结合使用往往能起到"先强调、后压缩"的互补效果。

以下是关于它们如何结合使用的深度解读和实战思路：

1. 核心逻辑：先 power，后 sigmoid

在因子流水线中，通常的顺序是：

原始信号
（如
`rank(close)`
,
`ts_sum(returns, 5)`
等）。

标准化
（如
`zscore`
）。

signed_power
：用于
增强
或
衰减
信号的特定区域。

sigmoid
：用于
压缩
输出到有界范围，提高稳定性或模拟概率。

核心理念：
利用
`signed_power`
重塑分布形状，再利用
`sigmoid`
将重塑后的分布柔和地压缩到 [0,1] 区间。

2. 结合场景一：突出极端值，并防止极值溢出

场景：
假设你通过
`zscore(returns)`
得到了一个近似正态分布的信号。这个信号可能有理论上的无穷大值（虽然概率很低）。

目标：
你想让那些
2 sigma 以上
的强信号变得更"强"（更有区分度），同时又要保证最终因子的输出范围是固定的，方便与其他因子融合。

公式示例：

python

`alpha = sigmoid ( signed_power ( zscore ( returns ) , 1.5`
- [code_template] `rank(close)`
- [code_template] `ts_sum(returns, 5)`
- [code_template] `zscore(returns)`
- [code_template] `signed_power ( zscore ( returns )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
