---
title: "ts_delay 与 ts_delta：变化是最小的信息单元"
type: forum_insight
permalink: memory/forum_insights/forum_43789952310679_ts_delay-ts_delta
item_id: 43789952310679
votes: 0
tags: [forum, high_turnover]
---

# ts_delay 与 ts_delta：变化是最小的信息单元

## Observations
- [summary] ts_delay 与 ts_delta：变化是最小的信息单元

如果把研究信号看成句子，那么
`ts_delay(x, d)`
是"引用上一句"，
`ts_delta(x, d)`
是"这句话跟上句话差在哪"。两句合起来，就组成了量化里最小的信息单元——
变化

`ts_delta(x, d) = x - ts_delay(x, d)`
，这个式子读法很多：

对价格类数据，它是动量；对库存、应收这类存量数据，它是"这个周期又积累了多少"。

对比率类数据（如毛利率、周转率），变化量比水平更有研究价值：水平跨公司不可比，但"这个季度比上个季度改善了几个点"是干净的相对信号。

`d`
的选择决定比较的基准日。拿
`d=1`
测日间变化，拿
`d=63`
测季度间变化，拿
`d=252`
测年度变化——研究什么周期，就用什么步长。

`last_diff_value(x, d)`
是个好搭档：它返回"过去 d 天里最后一次与当前值不同的值"，专门用于低频、阶梯状的字段（比如评级、治理评分这种不是每天变的），把"上次变动时是多少"记下来，比简单滞后更贴近语义。

注意一个细节：变化类算子会把信号从"水平"变成"边际"。边际信号通常换手更低、更抗宏观漂移，但噪声占比也会上升——多数研究会在变化之后跟一层平滑（见平滑篇）。
- [code_template] `ts_delay(x, d)`
- [code_template] `ts_delta(x, d)`
- [code_template] `ts_delta(x, d) = x - ts_delay(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
