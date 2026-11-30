---
title: "Double neutralization"
type: forum_insight
permalink: memory/forum_insights/forum_39082672915223_double-neutralization
item_id: 39082672915223
votes: 0
tags: [forum, general]
---

# Double neutralization

## Observations
- [summary] Sometimes an alpha may be biased by
two factors
like
country
and
industry
. To remove both at the same time, use
group_cartesian_product
, which creates groups of stocks with the
same country and industry
and neutralizes within them.

Applying group_neutralize twice in sequence eg

group_neutralize(group_neutralize(alpha, industry), country)
cannot be deemed as double neutralization since the second neutralization cancels the first one. True double neutralization requires
combined grouping
, not sequential neutralization.
- [code_template] `group_neutralize(group_neutralize(alpha, industry), country)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
