---
title: "【算子拆解】days_from_last_change：先确认序列是'阶梯型'，再谈应用（USA d1 / eps / est_eps）"
type: forum_insight
permalink: memory/forum_insights/forum_43664376847639_-days_from_last_change
item_id: 43664376847639
votes: 0
tags: [forum, general]
---

# 【算子拆解】days_from_last_change：先确认序列是"阶梯型"，再谈应用（USA d1 / eps / est_eps）

## Observations
- [summary] 这个算子在官方算子库里只有一句话："Amount of days since last change of x"，例子是某票最近 7 天（最新在前）(2,2,2,7,5,16,1)，输出 3——当前值已连续保持 3 天，变化当天记 0。

它不是信号，是计时器。
它只说"上一次精确不相等离现在多久"，没有幅度、没有方向。所以前提是：
只有阶梯型（分段常值）序列上才有信息。

当"门"，别当"权重"。
官方 Learn 两处用到它，都是门：《Finding Consultant Alphas》迭代 1 写作
`event = days_from_last_change(eps) <= 5 && ts_delay(est_eps,10) < eps; trade_when(event, rank(eps/est_eps), -1)`
（USA / decay 4 / subindustry），文档的说法是判断"财报是不是刚发布"，方向交给
`rank(eps/est_eps)`
；Model77 数据文档里 6 个月动量那条 idea，也是先用它过滤掉刚出财报的票。原因很直白：新鲜度没有多空含义，有方向的是事件内容。直接
`rank(days_from_last_change(eps))`
当因子还有第二个麻烦——财报季里大量票同两周一起归零，横截面被聚簇压扁，rank 一堆并列，权重跟着财报日历跳。

适合哪类因子？按"更新结构"分，不按数据大类分：

低频财报基本面（
`eps`
、
`sales`
、
`assets`
）：天然的"距上次财报日历钟"，适合 PEAD 这类事件的时窗控制。

事件标记 / flag：直接就是"距上次事件 N 天"的门。

上手前必查三件事：

覆盖率。USA / d1 / TOP3000 下
`eps`
只有 0.5（fundamental6），
`est_eps`
0.7848（analyst4）。时钟只在有值的票上有定义，剩下那半个 universe 怎么办，先想清楚再谈中性化和分组。

0 的多义性。算子库只写了"距上次变化的天数"，没写 NaN 与序列起点。所以
`<= N`
开门时最好再叠一个存在性条件（字段非 NaN），否则"刚更新"和"数据缺失"会被同一道门放进来
- [code_template] `ts_delay(est_eps,10)`
- [code_template] `trade_when(event, rank(eps/est_eps), -1)`
- [code_template] `rank(eps/est_eps)`
- [code_template] `rank(days_from_last_change(eps))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
