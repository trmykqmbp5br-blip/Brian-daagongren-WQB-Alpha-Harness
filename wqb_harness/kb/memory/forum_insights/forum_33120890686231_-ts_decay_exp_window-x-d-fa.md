---
title: "如何使用ts_decay_exp_window(x, d, factor = f)这个操作符？"
type: forum_insight
permalink: memory/forum_insights/forum_33120890686231_-ts_decay_exp_window-x-d-fa
item_id: 33120890686231
votes: 0
tags: [forum, general]
---

# 如何使用ts_decay_exp_window(x, d, factor = f)这个操作符？

## Observations
- [summary] `ts_decay_exp_window`
是WorldQuant Brain平台中用于计算时间序列指数衰减的操作符，它会对输入序列施加指数衰减权重。

函数签名

`ts_decay_exp_window ( x , d , factor = f )`

参数说明

`x`
: 输入的时间序列数据(如价格、因子值等)

`d`
: 回溯窗口长度(以天为单位)

`factor`
: 衰减因子(可选参数)，控制衰减速度

功能描述

这个操作符会:

在给定的时间窗口d内

对x的历史值施加指数衰减权重

计算加权平均值

衰减速度由factor参数控制

使用示例

示例1：基本用法

`# 对过去20天的收盘价进行指数衰减加权 decay_close = ts_decay_exp_window ( close , 20 )`

示例2：指定衰减因子
- [code_template] `ts_decay_exp_window ( x , d , factor = f )`
- [code_template] `ts_decay_exp_window ( close , 20 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
