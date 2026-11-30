---
title: "USING CUSTOM NEUTRALIZATION SETTINGS TO IMPROVE ALPHA PERFORMANCE"
type: forum_insight
permalink: memory/forum_insights/forum_37593607283863_using-custom-neutralization-sett
item_id: 37593607283863
votes: 0
tags: [forum, general]
---

# USING CUSTOM NEUTRALIZATION SETTINGS TO IMPROVE ALPHA PERFORMANCE

## Observations
- [summary] What is Neutralization?

Neutralization is a technique used to reduce risk in alpha signals. It works by distributing capital evenly across long and short positions to offset event-driven effects on stock prices within a chosen group. For a deeper dive into how neutralization works, check out this post.

Typical Neutralization

We generally discourage unneutralized alphas. By default, options like
`"MARKET"`
,
`"SECTOR"`
,
`"INDUSTRY"`
, and
`"SUBINDUSTRY"`
automatically neutralize your alpha against these broad risk factors.

Custom Neutralization

Beyond the standard options, you can create
custom groups
for neutralization using the
`group_neutralize()`
operator.

Example:

`CUSTOM_GROUP = floor(rank(cap) * 4.99 );
group_neutralize(alpha, CUSTOM_GROUP)`

How it works:

Scale the
`rank(cap)`
vector from 0 to 1.
- [code_template] `rank(cap) * 4.99 )`
- [code_template] `group_neutralize(alpha, CUSTOM_GROUP)`
- [code_template] `rank(cap)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
