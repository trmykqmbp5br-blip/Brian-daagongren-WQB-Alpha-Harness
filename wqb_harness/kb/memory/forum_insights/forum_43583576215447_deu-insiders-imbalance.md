---
title: "DEU 区域 Insiders / Imbalance 数据集：表达式模板骨架分享（field 占位版）"
type: forum_insight
permalink: memory/forum_insights/forum_43583576215447_deu-insiders-imbalance
item_id: 43583576215447
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# DEU 区域 Insiders / Imbalance 数据集：表达式模板骨架分享（field 占位版）

## Observations
- [summary] DEU 区域 Insiders / Imbalance 数据集：表达式模板骨架分享（field 占位版）

各位好。这里分享一组我在 2026 Q3 于
DEU 区域
打磨的
Insiders
与
Imbalance
两类数据集表达式模板骨架。

一、适用 Settings 画像

区域 / 股票池
：DEU / TOP500 / delay = 1

中性化
：Insiders 偏 INDUSTRY；Imbalance 偏 MARKET 或 SECTOR

decay
：Insiders 3 ~ 5；Imbalance 1 ~ 4

truncation
：0.06 ~ 0.10

换手
：Insiders 与 imb5 族属低换手（turnover 通常 < 0.2）；订单簿失衡族偏高换手

二、Insiders 模板

数据集背景：
`Smart Insider Transaction Aggregates`
（矩阵型字段：方向显著性、二级市场买入股数/均量、总买入股数）+
`Global Insider Trading Data`
（向量型字段：交易显著性、成交价）。

INS-DEU-01 多腿 max 归并 + 时间轴平滑（主力骨架）

`ts_mean(
max(
max(rank(ts_mean(field1, 10)),
max(rank(ts_mean(field1, 105)),
max(rank(ts_mean(field1, 120)),
max(rank(ts_mean(field1, 180)),
rank(ts_mean(field1, 250)))))),
max(
rank(ts_mean(vec_stddev(field2), 187)),
max(
max(rank(ts_mean(vec_percentage(field3, percentage=0.9), 140)),
rank(ts_mean(vec_percentage(field3, percentage=0.9), 250))),
max(
max(rank(ts_mean(field4, 10)),
max(rank(ts_mean(field4, 136)), rank(ts_mean(field4, 250)))),
max(
max(rank(ts_mean(field5, 10)),
max(rank(ts_mean(field5, 136)), rank(ts_mean(field5, 250)))),
rank(reverse(ts_arg_max(field6, 250))))
)
)
)
),
40
)`

字段说明
：field1 = 主方向显著性（MATRIX）· field2 = 交易显著性（VECTOR）· field3 = 成交价（VECTOR）· field4 / field5 = 二级市场买入股数类两枚（MATRIX）· field6 = 总买入股数（MATRIX）

结构要点
：每条腿先
`rank`
去量纲，再用
`max`
做多腿归并（等价于「只要有一条腿强就强」），最后外套 40 日
`ts_mean`
平滑换手。向量字段必须先降维（
`vec_stddev`
/
`vec_percentage`
/
`vec_avg`
等）才能与矩阵字段同框比
- [code_template] `rank(ts_mean(field1, 10))`
- [code_template] `rank(ts_mean(field1, 105))`
- [code_template] `rank(ts_mean(field1, 120))`
- [code_template] `rank(ts_mean(field1, 180))`
- [code_template] `rank(ts_mean(field1, 250))))))`
- [code_template] `rank(ts_mean(vec_stddev(field2), 187))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
