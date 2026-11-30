---
title: "Using Relationship Data in Equity Datasets"
type: forum_insight
permalink: memory/forum_insights/forum_39003879419671_using-relationship-data-in-equit
item_id: 39003879419671
votes: 0
tags: [forum, general]
---

# Using Relationship Data in Equity Datasets

## Observations
- [summary] Relationship data captures connections between companies and can be used in alphas depending on the datafield format.

1. Group Form
Group relationship fields classify stocks into connected groups (e.g., sectors or related entities). These can be used with custom neutralization:
`group_neutralize(alpha, group)`

Since many grouping fields are sparse, it is recommended to apply
`densify()`
to avoid errors:
`group_neutralize(alpha, densify(group))`

Using this approach allows relationship data to capture competitive structure and improve alpha signals.
- [code_template] `group_neutralize(alpha, group)`
- [code_template] `group_neutralize(alpha, densify(group))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
