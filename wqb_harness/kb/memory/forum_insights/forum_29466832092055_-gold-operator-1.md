---
title: "【学习笔记】Gold普遍有权限的Operator 1"
type: forum_insight
permalink: memory/forum_insights/forum_29466832092055_-gold-operator-1
item_id: 29466832092055
votes: 0
tags: [forum, general]
---

# 【学习笔记】Gold普遍有权限的Operator 1

## Observations
- [summary] 1. ts_zscore

功能说明
：计算时间序列的Z-score标准化值。
参数说明
：

- x: 输入数据

- d: 回看天数

Z-score定义：Z-score(标准分)是一个统计学概念，表示一个观测值与平均值的偏离程度，以标准差为单位。

Z-score = (原始值 - 均值) / 标准差

假设我们有一只股票最近5天的收盘价：100,102,101,103,99
1. 均值 = (100 + 102 + 101 + 103 + 99) / 5 = 101元
2. 差值平方：(100-101)² + (102-101)² + (101-101)² + (103-101)² + (99-101)²
= 1 + 1 + 0 + 4 + 4 = 10
3. 标准差 = √(10/5) ≈ 1.414元

- z-score为负表示低于平均水平
- z-score为正表示高于平均水平
- |z-score| 越大表示偏离程度越大

使用示例：

`# 基于均值回归的反转策略 -ts_zscore(returns, 5)  # 短期超涨/超跌反转 # 均值回归策略 -ts_zscore(close/ts_delay(close,1) - 1, 5)  # 短期收益率均值回归`

2. ts_rank

功能说明
：计算时间序列中当前值的历史百分位排名。
参数说明：

- x: 输入数据

- d: 回看天数

使用示例：

`# ts_zscore和ts_rank的区别 # ts_zscore关注偏离程度 ts_zscore(returns, 20)  # 收益偏离标准差 # ts_rank关注相对位置 ts_rank(returns, 20)    # 收益历史分位`

3. group_neutralize

功能说明
：按组别对数据进行中性化处理。

group_neutralize(x, group) = x - group_mean(x, 1, group)

参数说明：

- x: 输入数据

- group: 分组变量

实际应用场景：

`# 1. 消除行业效应 # 当我们想要获得行业中性的纯因子暴露时： # 获取行业中性的ROE因子 pure_roe = group_neutralize(fnd23_roe, industry) # 获取行业中性的动量因子 pure_momentum = group_neutralize(ts_rank(returns, 20), industry) # 2. 消除规模效应 # 当我们想要消除大小市值的系统性影响： # 按市值五分组进行中性化 size_neutral = group_neutralize( alpha_signal, bucket(rank(market_cap), range="0,1,0.2")  # 市值五分组 )`

4. bucket

功能说明
：将连续变量转换为用户指定的分组索引。这个oper
- [code_template] `ts_zscore(returns, 5) # 短期超涨/超跌反转 # 均值回归策略 -ts_zscore(close/ts_delay(close,1) - 1, 5)`
- [code_template] `ts_zscore(returns, 20) # 收益偏离标准差 # ts_rank关注相对位置 ts_rank(returns, 20)`
- [code_template] `group_neutralize(x, group) = x - group_mean(x, 1, group)`
- [code_template] `group_neutralize(fnd23_roe, industry) # 获取行业中性的动量因子 pure_momentum = group_neutralize(ts_rank(returns, 20), industry)`
- [code_template] `group_neutralize( alpha_signal, bucket(rank(market_cap), range="0,1,0.2") # 市值五分组 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
