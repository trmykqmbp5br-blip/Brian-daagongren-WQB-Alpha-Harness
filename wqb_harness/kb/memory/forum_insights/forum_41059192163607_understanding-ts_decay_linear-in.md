---
title: "Understanding ts_decay_linear in Alpha Research"
type: forum_insight
permalink: memory/forum_insights/forum_41059192163607_understanding-ts_decay_linear-in
item_id: 41059192163607
votes: 0
tags: [forum, concentrated_weight]
---

# Understanding ts_decay_linear in Alpha Research

## Observations
- [summary] One of the most useful operators in quantitative research is
`ts_decay_linear`
. It applies a linearly weighted average to historical data, giving
more importance to recent observations
while still incorporating older information.

Why use
`ts_decay_linear`
?

Emphasizes the most recent market behavior.

Reduces the impact of outdated data.

Helps smooth noisy signals without completely removing historical context.

Can improve alpha stability by highlighting current trends.

Example

`ts_decay_linear(rank(returns), 20)`
- [code_template] `ts_decay_linear(rank(returns), 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
