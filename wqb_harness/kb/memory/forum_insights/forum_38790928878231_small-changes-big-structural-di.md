---
title: "Small Changes, Big Structural Differences"
type: forum_insight
permalink: memory/forum_insights/forum_38790928878231_small-changes-big-structural-di
item_id: 38790928878231
votes: 0
tags: [forum, high_turnover]
---

# Small Changes, Big Structural Differences

## Observations
- [summary] “Something I’ve been experimenting with lately is how small structural tweaks can completely change an Alpha’s behavior.For example, I noticed that simply switching the order of smoothing and ranking:

`rank(ts_mean(x, 20))`
vs
`ts_mean(rank(x), 20)`

can lead to very different stability, turnover, and correlation profiles.The first tends to preserve signal structure before normalization, while the second often compresses variation too early.It made me realize that Alpha design is less about
what
operators you use, and more about
how information flows through them

Curious if others have observed similar sensitivity to operator ordering?
”
- [code_template] `rank(ts_mean(x, 20))`
- [code_template] `ts_mean(rank(x), 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
