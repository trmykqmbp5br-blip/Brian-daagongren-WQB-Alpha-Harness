---
title: "【Alpha Idea】赠低op低corr模板——月营收增长不看单月爆发：寻找持续增长"
type: forum_insight
permalink: memory/forum_insights/forum_43798292615703_-alpha-idea-op-corr
item_id: 43798292615703
votes: 0
tags: [forum, general]
---

# 【Alpha Idea】赠低op低corr模板——月营收增长不看单月爆发：寻找持续增长

## Observations
- [summary] 我为什么没有直接追逐最高的单月增长？

上市公司会披露月度营收，因此月营收同比或环比增长是很自然的基本面信号。

但单月增长很容易受到春节错位、工作日数量、一次性订单、低基数和收入确认时点影响。某个月突然增长 50%，不一定比连续多个月温和增长更可靠。

所以我想测试的并不是：

谁这个月增长最快？

而是：

谁在过去一年里保持了更高、同时更稳定的月销售增长？

最终 Alpha 只使用一个月销售环比增长字段。
`ts_ir`
同时衡量增长的平均水平和波动，sector neutralization 再去除板块共同景气。

一、数据与经济含义

Dataset：

`fundamental42 — Sales Data`

字段：

`fnd42_mom_percent_monthly_sale`

官方描述：

`Month-over-month percentage change in monthly sales:
(this month - previous month) / previous month * 100`

字段信息：

类型：VECTOR

Region / Universe / Delay：TWN / TOP500 / D1

Coverage：74.88%

Date Coverage：95.07%

User Count：42

Alpha Count：100

这个字段覆盖率并不高，约四分之一股票在部分时点没有有效值。因此，这条 Alpha 不能被解释为适用于所有公司的通用增长因子。

但它有一个优点：相比季度财报，月度营收更及时，能够较早反映订单、出货和需求变化。

二、完整表达式

`group_neutralize(
ts_ir(
vec_avg(fnd42_mom_percent_monthly_sale),
252
),
sector
)`

表达式只有一条经济
- [code_template] `vec_avg(fnd42_mom_percent_monthly_sale)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
