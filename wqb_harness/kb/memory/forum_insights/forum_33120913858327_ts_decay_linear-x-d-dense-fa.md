---
title: "ts_decay_linear(x, d, dense = false)这个操作符该如何使用？"
type: forum_insight
permalink: memory/forum_insights/forum_33120913858327_ts_decay_linear-x-d-dense-fa
item_id: 33120913858327
votes: 0
tags: [forum, general]
---

# ts_decay_linear(x, d, dense = false)这个操作符该如何使用？

## Observations
- [summary] `ts_decay_linear`
是WorldQuant Brain平台中用于计算时间序列线性衰减的操作符，它会对输入序列施加线性递减的权重。

函数签名

`ts_decay_linear ( x , d , dense = False )`

参数说明

`x`
：输入的时间序列数据（如价格、因子值等）

`d`
：回溯窗口长度（以天为单位）

`dense`
：布尔参数（可选，默认为False）：

当
`False`
时，仅使用非NaN值计算

当
`True`
时，使用窗口内所有值（包括NaN）

功能描述

这个操作符会：

在给定的时间窗口d内

对x的历史值施加线性递减权重（最近期权重最大）

计算加权平均值

权重分配方式：最近一天权重为d，前第二天为d-1，...，最早一天为1

使用示例

示例1：基本用法
- [code_template] `ts_decay_linear(x, d, dense = false)`
- [code_template] `ts_decay_linear ( x , d , dense = False )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
