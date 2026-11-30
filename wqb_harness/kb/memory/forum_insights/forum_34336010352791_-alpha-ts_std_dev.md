---
title: "在 Alpha 设计中如何应用 ts_std_dev 函数"
type: forum_insight
permalink: memory/forum_insights/forum_34336010352791_-alpha-ts_std_dev
item_id: 34336010352791
votes: 0
tags: [forum, general]
---

# 在 Alpha 设计中如何应用 ts_std_dev 函数

## Observations
- [summary] 函数语法
`ts_std_dev(x, d)`

x
：输入时间序列（例如：股票价格、交易量等）。

d
：用于计算标准差的天数（或时间窗口）。

含义
该函数返回序列
`x`
在最近
`d`
天内的标准差。标准差是衡量数值相对于均值的离散程度。

标准差高 → 波动大。

标准差低 → 波动小。

示例
假设某只股票 5 天的价格为：[100, 102, 101, 105, 98]
`ts_std_dev(price, 5)`
将计算这 5 个值的标准差。

实际应用

风险测量
：价格波动高通常意味着风险高。

Alpha 构建
：可与
`rank`
、
`delta`
、
`decay_linear`
等函数结合，生成交易信号。
- [code_template] `ts_std_dev(x, d)`
- [code_template] `ts_std_dev(price, 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
