---
title: "scale_down vs group_scale"
type: forum_insight
permalink: memory/forum_insights/forum_35374913528215_scale_down-vs-group_scale
item_id: 35374913528215
votes: 0
tags: [forum, general]
---

# scale_down vs group_scale

## Observations
- [summary] Both are normalization tools, but with different contexts.
`scale_down(x)`
rescales values globally, while
`group_scale(x, group)`
ensures comparability within subgroups.
Example: Using group-scale on ROE ensures fair cross-sector ranking (banks vs tech), whereas scale_down is better when mixing signals across datasets.
👉 Question: Which scaling approach do you find improves OS performance more — global or group-relative?
- [code_template] `group_scale(x, group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
