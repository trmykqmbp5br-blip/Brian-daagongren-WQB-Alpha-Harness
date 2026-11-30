---
title: "how do i combine small cap and large cap stocks?"
type: forum_insight
permalink: memory/forum_insights/forum_30414878964119_how-do-i-combine-small-cap-and-l
item_id: 30414878964119
votes: 0
tags: [forum, general]
---

# how do i combine small cap and large cap stocks?

## Observations
- [summary] large_cap = bucket(rank(cap),range='0.9,1,0.01',skipBoth=True);

small_cap = bucket(rank(cap),range='0.01,0.2,0.01',skipBoth=True);

how do i combine both of these?
- [code_template] `bucket(rank(cap),range='0.9,1,0.01',skipBoth=True)`
- [code_template] `bucket(rank(cap),range='0.01,0.2,0.01',skipBoth=True)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
