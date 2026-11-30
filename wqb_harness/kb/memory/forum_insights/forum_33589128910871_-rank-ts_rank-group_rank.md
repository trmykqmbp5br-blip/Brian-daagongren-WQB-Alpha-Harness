---
title: "谈一谈rank、ts_rank 和 group_rank的区别"
type: forum_insight
permalink: memory/forum_insights/forum_33589128910871_-rank-ts_rank-group_rank
item_id: 33589128910871
votes: 0
tags: [forum, general]
---

# 谈一谈rank、ts_rank 和 group_rank的区别

## Observations
- [summary] rank(x) —— 横截面排名（Cross-Sectional Rank）

✅ 功能：

在某一天，
对所有股票的 x 值进行从小到大排序
，并归一化为 [0, 1]

适用于你想要在当日选出“最强”或“最弱”的股票

示例：

alpha = rank(close)

含义：当天收盘价在市场中越高 → 因子值越大

用于构建：

横截面 Alpha（cross-sectional alpha）

比如择股：选出当前在所有股票中最特殊的一部分

2. ts_rank(x, N) —— 时间序列排名（Time Series Rank）

✅ 功能：

对单只股票的 x，在过去 N 天内进行排序，归一为 [0, 1]

适用于你想看“今天的值在历史上的位置”

示例：

alpha = ts_rank(close, 10)

含义：当前价格在过去 10 天中是高还是低？越高 → 因子值越大

用于构建：

趋势型因子（趋势强度）

价格偏离因子（与历史均值对比）

3. group_rank(x, group) —— 分组横截面排名（Group-wise Cross-sectional Rank）

✅ 功能：

在当日，
对每个“组”内的股票单独排序

group 可以是 industry, sector, bucket(rank(cap), range='0.1,1,0.1') 等

示例：

alpha = group_rank(close, industry)

含义：今天收盘价在
行业内
排第几名？归一为 [0, 1]

用于构建：

行业中性
的择股因子

比如你想避免“高价科技股 vs 低价银行股”的误导

三者区别对比表：

函数

排名维度

是否时间相关

用途类型

场景

rank(x)

所有股票

否（只看当日）

横截面

当前所有股票中选强者

ts_rank(x,N)

某只股票

是（看过去 N 天）

时间序列

看趋势/回归/价格偏离

group_rank(x,group)

同一组内股票

否（只看当日）

横截面（但行业中性）

行业内选股，保持行
- [code_template] `rank(close)`
- [code_template] `ts_rank(x, N)`
- [code_template] `ts_rank(close, 10)`
- [code_template] `group_rank(x, group)`
- [code_template] `bucket(rank(cap), range='0.1,1,0.1')`
- [code_template] `group_rank(close, industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
