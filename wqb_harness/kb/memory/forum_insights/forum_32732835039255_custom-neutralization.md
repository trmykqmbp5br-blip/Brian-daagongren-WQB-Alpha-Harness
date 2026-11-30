---
title: "custom neutralization"
type: forum_insight
permalink: memory/forum_insights/forum_32732835039255_custom-neutralization
item_id: 32732835039255
votes: 0
tags: [forum, general]
---

# custom neutralization

## Observations
- [summary] Instead of using the groups available in worldquant settings, creating your custom groups cam be vital to improve your alpha perfomance and reduce correlation. This cam be achieved using the bucket operator.

for instance , custom=bucket(rank(cap),range="0,1,0.1") this creates ten buckets as we have a range on 0 to 1 with a gap of 0.1 , you can increase the number of buckets by increasing of decreasing the gap.

group_neutralize(your alpha,custom)
- [code_template] `bucket(rank(cap),range="0,1,0.1")`
- [code_template] `group_neutralize(your alpha,custom)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
