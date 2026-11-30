---
title: "以天数为信号：ts_arg_max、ts_arg_min 与变化节奏"
type: forum_insight
permalink: memory/forum_insights/forum_43789932496279_-ts_arg_max-ts_arg_min
item_id: 43789932496279
votes: 0
tags: [forum, general]
---

# 以天数为信号：ts_arg_max、ts_arg_min 与变化节奏

## Observations
- [summary] 以天数为信号：ts_arg_max、ts_arg_min 与变化节奏

`ts_arg_max(x, d)`
回答一个很具体的问题：过去 d 天里，最高值发生在
几天前
？今天就是最高则返回 0，昨天则返回 1，以此类推。
`ts_arg_min`
同理，问的是最低点。

这类「距离天数」的输出，本质是
节奏信息
：

对价格类序列，
`ts_arg_max`
小（高位是近期）意味着趋势还热着；
`ts_arg_min`
小意味着探底刚发生。两者组合可以描述"当前处于周期的哪个段位"。

对低频字段（评级调整、治理事件、监管动作），这类算子把"上次变动过去了多久"变成数，天然适合做事件衰减类处理——事情越新鲜，权重越高，这可以用
`ts_delay`
配合手写，也可以直接由天数刻度来构造。

`days_from_last_change(x)`
更进一步：专门返回"这个变量上次发生变化距今天数"。对『阶梯状』数据（不是每天更新）它是更贴合语义的选择，比如月度更新的财务指标，它在没更新的日子里保持不变，这个算子能告诉你"这个值已经多久没动了"。

把它们当解释变量时，注意方向要翻成"越近越强"的形式通常更合理：比如
`1 / (1 + ts_arg_min(x, d))`
这种单调递减映射，比裸天数更接近"新鲜度"的直觉。而裸天数本身，更适合做描述性统计和异常检测——一家公司历史新高天数突然变得很大，本身就值得关注。
- [code_template] `ts_arg_max(x, d)`
- [code_template] `ts_arg_min(x, d))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
