---
title: "组里有什么：从 group_sum 数到 group_count"
type: forum_insight
permalink: memory/forum_insights/forum_43789935427351_-group_sum-group_count
item_id: 43789935427351
votes: 0
tags: [forum, general]
---

# 组里有什么：从 group_sum 数到 group_count

## Observations
- [summary] 组里有什么：从 group_sum 数到 group_count

看 group 家族时，注意力常被
`group_neutralize`
这类"高级"算子吸引，但最朴素的那几个反而信息量很足：

`group_sum(x, group)`
：组内加总。对流量类数据（如成交、营收、公告数），组的合计就是"行业总量"，用它做分母就能把个股变成"行业占比"。

`group_mean(x, group)`
：组均值——
`group_neutralize`
的分母，本身也是“行业常态”的估计。

`group_median`
/
`group_percentage(., 0.5)`
：中位数版本。比均值抗离群，当组内有极端值时更稳妥。

`group_std_dev`
：组内离散度——研究"行业分化"时就是它。

`group_count(x, group)`
：最特别的一个，它统计的是
组里有多少个有效值
。它的意义不止于计数：组内有效样本太少时，组均值的估计本身就不可靠；
`group_count`
能帮你标记"该组统计量可信度不足"的日子。

于是便有了一个很实用的检查流程：先
`group_count`
确认组内样本量，再
`group_mean/median`
构造组基准，最后用
`(x - 组基准)`
得到行业内偏离。顺序反了（不看样本量直接用组均值），等于是把噪声一路传了下去。

最后，
`group_coalesce(g1, g2, ...)`
可以给组定义做"兜底"：当 g1 覆盖不了全市场时，用 g2 补——有缺失的组别也能继续参与分析。
- [code_template] `group_sum(x, group)`
- [code_template] `group_mean(x, group)`
- [code_template] `group_percentage(., 0.5)`
- [code_template] `group_count(x, group)`
- [code_template] `group_coalesce(g1, g2, ...)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
