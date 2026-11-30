---
title: "[BRAIN TIPS] Double Neutralization with group_cartesian_product"
type: forum_insight
permalink: memory/forum_insights/forum_44672907143447_-brain-tips-double-neutralizati
item_id: 44672907143447
votes: 0
tags: [forum, general]
---

# [BRAIN TIPS] Double Neutralization with group_cartesian_product

## Observations
- [summary] The problem

In multi-country regions (EUR, ASI, GLB) you often need to control for two things at once, such as country and industry.

Don’t do this:

`group_neutralize(group_neutralize(alpha, industry), country)`

The second neutralization partly undoes the first. Sequential neutralization is not the same as double neutralization.

Do this instead.
Build one combined group, so every stock is compared only with peers in the
same country and same industry
:

`alpha = ts_rank(eps, 252)
group = densify(group_cartesian_product(industry, country))
group_neutralize(alpha, group)`

USA example
(sector plus another grouping):

`group = group_cartesian_product(sector, sta1_top1000c50)
alpha = group_rank(ts_rank(eps, 252), group)
group_neutralize(alpha, group)`

Using the same combined group in all group operators means every step works on the same peer set.

Tips

Use the combined group in both
`group_rank`
and
`group_neutralize`
so they stay consistent.

Use
`densify`
on combined groups. It keeps group ids compact, which is especially helpful for large cartesian products.

Watch group sizes. Too many tiny groups (for example subindustry × country) leave few stocks per group and can add noise. Start with industry × country.

Tr
- [code_template] `group_neutralize(group_neutralize(alpha, industry), country)`
- [code_template] `ts_rank(eps, 252)`
- [code_template] `group_cartesian_product(industry, country))`
- [code_template] `group_neutralize(alpha, group)`
- [code_template] `group_cartesian_product(sector, sta1_top1000c50)`
- [code_template] `group_rank(ts_rank(eps, 252), group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
