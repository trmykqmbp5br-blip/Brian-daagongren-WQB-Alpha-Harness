---
title: "【操作符对比】group_backfill 和 ts_backfill 的选型决策：别再用错了"
type: forum_insight
permalink: memory/forum_insights/forum_41724160579479_-group_backfill-ts_backf
item_id: 41724160579479
votes: 0
tags: [forum, general]
---

# 【操作符对比】group_backfill 和 ts_backfill 的选型决策：别再用错了

## Observations
- [summary] 缺失值处理是 Alpha 开发中最不起眼、但选错了影响最大的环节之一。大部分人的习惯是：看到 NaN → 直接
`ts_backfill(field, 60)`
。但
`group_backfill`
在很多场景下其实更合适，两者的选择不能凭习惯。
两者的本质区别
`ts_backfill(x, d)`
：用过去 d 天内 x 的最近非 NaN 值填充。依赖的是
时序连续性
`group_backfill(x, d, group)`
：在同一个 group（如行业）内部，用过去 d 天内该 group 的最近非 NaN 值填充。依赖的是
截面同质化
关键差异：ts_backfill 填的是"这只股票自己过去的值"，group_backfill 填的是"这只股票所在行业过去的值"。两者填出来的东西可能完全不同。
什么时候该用 group_backfill 而不是 ts_backfill
经典场景：季度财报字段在某个月突然大面积缺失（因为财报还没发布）。如果用 ts_backfill，填的是"这只股票上个季度的老数据"——已经过期了。用 group_backfill 填的是"本行业其他已发布财报的公司的平均值"——虽然不够精确，但至少是同一季度的同类数据，时效性远好于上季度。
操作判断：如果你的字段缺失是因为"发布周期"（财报、分析师预测等有固定发布节奏的数据），用 group_backfill。缺失是因为"偶发故障"（某一天数据源中断），用 ts_backfill。
什么时候 ts_backfill 更好
高频数据（日频量价、news/sentiment 等）的缺失通常是随机偶发的——某只股票在某个非交易日没数据。这种场景下 ts_backfill 填的前一天值是最接近真实值的，group_backfill 反而引入了行业噪声。
两者都不够时的进阶方案
遇到连续长时间缺失（比如某只小盘股一整年没有分析师覆盖），ts_backfill 填的是一年前的 stale 数据，group_backfill 填的是大盘股的行业均值（偏差也很大）。这时候两个都不够好，建议直接上
`trade_when`
限制该股票的参与度，而不是用填值蒙混过关。
- [code_template] `ts_backfill(field, 60)`
- [code_template] `ts_backfill(x, d)`
- [code_template] `group_backfill(x, d, group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
