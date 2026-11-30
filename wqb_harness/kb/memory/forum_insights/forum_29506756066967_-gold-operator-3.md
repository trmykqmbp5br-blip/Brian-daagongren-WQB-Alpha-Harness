---
title: "【学习笔记】Gold普遍有权限的Operator 3"
type: forum_insight
permalink: memory/forum_insights/forum_29506756066967_-gold-operator-3
item_id: 29506756066967
votes: 0
tags: [forum, concentrated_weight]
---

# 【学习笔记】Gold普遍有权限的Operator 3

## Observations
- [summary] 21. ts_av_diff

功能说明
：计算当前值与过去d天平均值的差值，同时会特殊处理NaN值（在计算平均值时忽略NaN）。

计算公式：

`ts_av_diff(x, d) = x - ts_mean(x, d) # 其中ts_mean在计算时会忽略NaN值`

参数说明：

- x: 输入数据

- d: 回看天数

使用示例：

`# 计算价格相对于均线的偏离 price_deviation = ts_av_diff(close, 20)  # 相对20日均线偏离 # 计算成交量异常 volume_anomaly = ts_av_diff(volume, 5)   # 相对5日均量偏离 # 计算收益率异常 returns_anomaly = ts_av_diff(returns, 10) # 相对10日平均收益偏离`

22. group_mean

功能说明：
计算同一组内所有元素的加权平均值，并将该平均值赋给该组内的所有元素。

参数说明：

- x: 输入数据

- g: 分组变量

- weight: 权重(可选)

使用示例：

`# 计算行业平均PE industry_pe = group_mean( pe_ratio,           # 个股PE market_cap,         # 市值作为权重 industry_code       # 行业分组 )`

22. group_backfill

功能说明：
当某个数据点为NaN时，使用同组内其他资产过去d天的数据计算经过winsorize处理的均值来填充。

参数说明：

- x: 需要填充的数据

- group: 分组依据（如行业、部门等）

- d: 回看天数

- std: winsorize的标准差倍数（默认4.0）

工作原理：

识别NaN值

收集同组资产过去d天的非NaN值

计算这些值的均值和标准差

进行winsorize处理（截断异常值）

用处理后的均值填充NaN

计算过程

`# 假设有3只股票(i1, i2, i3)在同一个组，过去4天的数据： i1 = [4,  2, 5, 5]    # 最新数据在最左边 i2 = [7,  NaN, 2, 9] i3 = [NaN, -4, 2, NaN] # 处理步骤： 1. 找出需要填充的NaN：i3的最新值 2. 收集同组内所有非NaN值：[4, 2, 5, 5, 7, 2, 9, -4, 2] 3. 计算统计量： mean = 3.56 stddev =`
- [code_template] `ts_av_diff(x, d) = x - ts_mean(x, d)`
- [code_template] `ts_av_diff(close, 20) # 相对20日均线偏离 # 计算成交量异常 volume_anomaly = ts_av_diff(volume, 5) # 相对5日均量偏离 # 计算收益率异常 returns_anomaly = ts_av_diff(returns, 10)`
- [code_template] `group_mean( pe_ratio, # 个股PE market_cap, # 市值作为权重 industry_code # 行业分组 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
