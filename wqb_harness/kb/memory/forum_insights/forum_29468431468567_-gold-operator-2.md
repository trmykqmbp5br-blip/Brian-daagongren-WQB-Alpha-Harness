---
title: "【学习笔记】Gold普遍有权限的Operator 2"
type: forum_insight
permalink: memory/forum_insights/forum_29468431468567_-gold-operator-2
item_id: 29468431468567
votes: 0
tags: [forum, high_turnover]
---

# 【学习笔记】Gold普遍有权限的Operator 2

## Observations
- [summary] 11. ts_target_tvr_delta_limit

功能说明
：通过调整lambda参数，使得信号的换手率(turnover)达到目标值。这是对ts_delta_limit的优化版本，可以自动寻找合适的lambda值。

参数说明：

- x: 输入信号

- y: 流动性约束（可以是adv20、成交量或常数）

- lambda_min: lambda的最小值（默认0）

- lambda_max: lambda的最大值（默认1）

- target_tvr: 目标换手率（默认0.1，即10%）

使用示例：

`# 使用固定值作为约束 position = ts_target_tvr_delta_limit( alpha,          # 原始信号 1.0,           # 常数约束 lambda_min=0.1, # 最小lambda lambda_max=0.8, # 最大lambda target_tvr=0.15 # 目标15%换手率 )`

12. ts_decay_exp_window

功能说明：
对时间序列进行指数衰减加权平均，近期数据获得更大权重。

参数说明：

- x: 输入序列（必需）需要进行衰减处理的原始数据

- d: 时间窗口（必需）回溯的天数

- factor: 平滑因子（可选） 控制衰减速度(0, 1)

- 越接近0衰减越快

- 越接近1衰减越慢

- nan: NaN处理方式（可选）

- True：如果输入值为NaN则返回NaN

- False：如果所有值都是NaN则返回0

工作原理：

`# 原始数据（时间从左到右） Day:     1    2    3    4    5 close = [100, 102, 98,  105, 95] # 使用ts_decay_exp_window(close, 3, factor=0.5) # 对每一天进行计算（从第3天开始，因为需要3天的数据）： # Day 3的计算： window = [98, 102, 100] result_3 = (98*1 + 102*0.5 + 100*0.25) / (1 + 0.5 + 0.25) = 99.14 # Day 4的计算： window = [105, 98, 102] result_4 = (105*1 + 98*0.5 + 102*0.25) / (1 + 0.5 + 0.25) = 102.86 # Day 5的计算： window = [95, 105, 98] result_5 = (95*1 + 105*0.5 + 98*0.25) / (1 + 0.5 + 0.25) = 97.86 # 最终输出序列： Day:     1    2    3      4       5 result = [NaN, NaN, 99.14, 10`
- [code_template] `ts_target_tvr_delta_limit( alpha, # 原始信号 1.0, # 常数约束 lambda_min=0.1, # 最小lambda lambda_max=0.8, # 最大lambda target_tvr=0.15 # 目标15%换手率 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
