---
title: "双重中性化 vs. group_cartesian_product"
type: forum_insight
permalink: memory/forum_insights/forum_43667882062871_-vs-group_cartesian_produc
item_id: 43667882062871
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation]
---

# 双重中性化 vs. group_cartesian_product

## Observations
- [summary] 双重中性化（Double Neutralization）的核心价值在于同时控制两个分组维度的系统性暴露，而不是简单连续使用两次
`group_neutralize`
。例如在 ASI、EUR 和 GLB 等多国家区域，将
`industry`
与
`country`
通过
`group_cartesian_product`
组合，可以让 Alpha 在“同国家 × 同行业”的股票之间进行比较，从而更有效地降低国家和行业效应。相比
`group_neutralize(group_neutralize(alpha, industry), country)`
，这种方法可以避免第二次中性化部分抵消第一次调整的问题。

在实际 Alpha 研究中，我认为双重中性化不仅适用于 country × industry，也可以尝试 sector × statistical group、industry × risk group 等组合。不过分组并非越细越好，过度细分可能导致组内股票数量不足，使信号稳定性下降。因此，实际使用时应结合 Universe、Sharpe、Fitness、Turnover 和相关性进行测试，在风险暴露控制与 Alpha 信息保留之间寻找平衡。
- [code_template] `group_neutralize(group_neutralize(alpha, industry), country)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
