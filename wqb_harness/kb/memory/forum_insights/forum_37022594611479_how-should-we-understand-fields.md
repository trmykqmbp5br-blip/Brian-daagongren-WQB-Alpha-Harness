---
title: "How should we understand fields?"
type: forum_insight
permalink: memory/forum_insights/forum_37022594611479_how-should-we-understand-fields
item_id: 37022594611479
votes: 0
tags: [forum, general]
---

# How should we understand fields?

## Observations
- [summary] In the equation (rank(Ts_ArgMax(SignedPower(((returns < 0) ? stddev(returns, 20) : close), 2.), 5)) - 0.5) in equation 101, can the values ​​of `returns` and `close` be replaced with data from other datasets, such as `returns` being replaced with `pv47_spret`, since the description of `pv47_spret` mentions `returns`? I don't quite understand.
- [code_template] `rank(Ts_ArgMax(SignedPower(((returns < 0) ? stddev(returns, 20) : close), 2.), 5)) - 0.5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
