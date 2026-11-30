---
title: "How to utilize Group Data Fields"
type: forum_insight
permalink: memory/forum_insights/forum_36530603009431_how-to-utilize-group-data-fields
item_id: 36530603009431
votes: 0
tags: [forum, general]
---

# How to utilize Group Data Fields

## Observations
- [summary] Group data fields contain multiple values per date and instrument, so they must be converted into matrix fields using
vector operators
before being used with other matrix-based operators. Examples include
pv13
and
pv17
datasets in USA and ASI.

Besides using built-in group data, users can
create custom groups
with the
bucket()
operator. For example, bucketing
`rank(assets)`
into 10 ranges creates 10 groups from lowest to highest asset levels.

Groups can then be applied in functions like
group_zscore(alpha, group)
Before using any group, it’s best to apply
densify()
, which removes empty groups and improves performance.

asset_group = bucket(rank(assets), range="0.1, 1, 0.1");
group_zscore(alpha, densify(asset_group))
- [code_template] `rank(assets)`
- [code_template] `group_zscore(alpha, group)`
- [code_template] `bucket(rank(assets), range="0.1, 1, 0.1")`
- [code_template] `group_zscore(alpha, densify(asset_group))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
