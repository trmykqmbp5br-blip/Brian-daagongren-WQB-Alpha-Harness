---
title: "Combining group_rank with Neutralization"
type: forum_insight
permalink: memory/forum_insights/forum_35374955152151_combining-group_rank-with-neutra
item_id: 35374955152151
votes: 0
tags: [forum, general]
---

# Combining group_rank with Neutralization

## Observations
- [summary] `group_rank(x, group)`
normalizes signals within groups. When combined with
`neutralize`
, it can both standardize within peer sets and strip global biases.
Example:
`neutralize(group_rank(roic, industry), mkt_cap)`
ensures ROIC is peer-relative and free of size bias. This layered approach often improves robustness in OS.
👉 Question: Do you apply group ranks first then neutralization, or the reverse?
- [code_template] `group_rank(x, group)`
- [code_template] `group_rank(roic, industry), mkt_cap)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
