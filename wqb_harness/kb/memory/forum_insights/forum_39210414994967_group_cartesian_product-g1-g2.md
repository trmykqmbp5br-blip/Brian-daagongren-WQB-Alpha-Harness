---
title: "group_cartesian_product(g1, g2) 運算子介紹"
type: forum_insight
permalink: memory/forum_insights/forum_39210414994967_group_cartesian_product-g1-g2
item_id: 39210414994967
votes: 0
tags: [forum, general]
---

# group_cartesian_product(g1, g2) 運算子介紹

## Observations
- [summary] 在量化交易策略（Alpha）的開發中，數據的群組化（Grouping）是進行橫截面分析（Cross-sectional analysis）的核心。
`group_cartesian_product(g1, g2)`
是一個結構轉換運算子，其主要功能是將兩個獨立的群組架構合併為一個單一且更細分的新群組。

技術定義與邏輯分析

該運算子對兩個輸入群組
g
1
​
與
g
2
​
的唯一索引（Unique Indices）執行**笛卡兒積（Cartesian Product）**運算。

輸入
g
1
​
</
- [code_template] `group_cartesian_product(g1, g2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
