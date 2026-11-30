---
title: "Quick Tip: Using Custom Buckets for Neutralization"
type: forum_insight
permalink: memory/forum_insights/forum_35144133738135_quick-tip-using-custom-buckets
item_id: 35144133738135
votes: 0
tags: [forum, general]
---

# Quick Tip: Using Custom Buckets for Neutralization

## Observations
- [summary] Instead of relying only on SECTOR, INDUSTRY ... neutralization, try:

`my_group = bucket(rank( cap ), range = "0,1,0.1" ))
group_neutralize(alpha, my_group)`

This custom bucket method helps reduce correlation and stabilize performance.
Have you experimented with bucket-based neutralization yet?
- [code_template] `bucket(rank( cap ), range = "0,1,0.1" ))`
- [code_template] `group_neutralize(alpha, my_group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
