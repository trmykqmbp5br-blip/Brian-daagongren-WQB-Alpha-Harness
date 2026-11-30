---
title: "如何使用Group_max/min/mean操作符？"
type: forum_insight
permalink: memory/forum_insights/forum_33011010378519_-group_max-min-mean
item_id: 33011010378519
votes: 0
tags: [forum, general]
---

# 如何使用Group_max/min/mean操作符？

## Observations
- [summary] 在 WorldQuant Brain 平台中，group_max、group_mean 和 group_min 是用于 按组计算 的操作符，常用于因子构建、数据标准化、行业中性化等场景。以下是它们的 详细用法、核心逻辑、应用示例 和 注意事项。

1.
`group_max(x, group)`

功能

计算每个组（
`group`
）内变量
`x`
的最大值，并将组内所有元素的
`x`
值替换为该组的最大值。

公式

outputi=max⁡({xj∣groupj=groupi})
output
i
​
=
max
({
x
j
​
∣
group
j
​
=
group
i
- [code_template] `group_max(x, group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
