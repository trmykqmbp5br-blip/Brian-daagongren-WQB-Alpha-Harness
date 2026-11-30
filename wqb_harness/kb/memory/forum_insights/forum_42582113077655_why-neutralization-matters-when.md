---
title: "Why Neutralization Matters When Building a Good Alpha"
type: forum_insight
permalink: memory/forum_insights/forum_42582113077655_why-neutralization-matters-when
item_id: 42582113077655
votes: 0
tags: [forum, general]
---

# Why Neutralization Matters When Building a Good Alpha

## Observations
- [summary] One thing I’ve been paying more attention to when building alphas is
neutralization

Take this expression:
`group_neutralize(add(rank({field1}), rank({field2})), subindustry)`

The
`rank()`
functions first put the two signals on a comparable cross-sectional scale. We then combine them, but the final
`group_neutralize(..., subindustry)`
step is what makes the construction interesting.

Its purpose is to remove the part of the signal that can be explained by
subindustry exposure
, so the alpha is less dependent on simply being long or short certain subindustries and more focused on stock-specific information.

In simple terms:
is the alpha actually picking stocks, or is it just picking subindustries?

How do you usually think about neutralization when building your alphas?
- [code_template] `group_neutralize(add(rank({field1}), rank({field2})), subindustry)`
- [code_template] `group_neutralize(..., subindustry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
