---
title: "Understanding Group_cartesian_product"
type: forum_insight
permalink: memory/forum_insights/forum_37412514935703_understanding-group_cartesian_pr
item_id: 37412514935703
votes: 0
tags: [forum, general]
---

# Understanding Group_cartesian_product

## Observations
- [summary] group_cartesian_product creates all pairwise combinations of values within each group (e.g., sector, country). It’s used to model interactions between entities—such as stock–peer or factor–factor relationships—while preserving group boundaries, enabling relative comparison, interaction effects, or network-style signals without cross-group leakage.Proper format to use it.group_rank(x,group_cartesian_product(industry, subindustry))
- [code_template] `group_rank(x,group_cartesian_product(industry, subindustry))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
