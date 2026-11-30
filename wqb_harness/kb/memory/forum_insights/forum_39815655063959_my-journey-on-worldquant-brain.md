---
title: "My Journey on WorldQuant BRAIN – Learning Alpha Research"
type: forum_insight
permalink: memory/forum_insights/forum_39815655063959_my-journey-on-worldquant-brain
item_id: 39815655063959
votes: 0
tags: [forum, concentrated_weight]
---

# My Journey on WorldQuant BRAIN – Learning Alpha Research

## Observations
- [summary] Hi everyone,

I recently joined WorldQuant BRAIN and have been working on developing Alphas using different data categories such as price, sentiment, and options data.

Through this process, I’ve learned how to:

Use operators like
`rank`
,
`ts_decay_linear`
, and
`group_neutralize`

Improve Alpha performance by reducing noise and controlling weight concentration

Apply concepts like neutralization and smoothing to build more robust signals

One Alpha I explored uses long-term news sentiment combined with decay and ranking:

`rank(ts_decay_linear(ts_sum(vec_avg(nws12_afterhsz_sl), 354), 62))`

This approach focuses on capturing persistent sentiment trends while giving more importance to recent information.

Overall, this experience has helped me better understand how to construct and refine Alphas, and I’m looking forward to improving further and exploring more advanced strategies.

Happy to connect and learn from others here!
- [code_template] `rank(ts_decay_linear(ts_sum(vec_avg(nws12_afterhsz_sl), 354), 62))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
