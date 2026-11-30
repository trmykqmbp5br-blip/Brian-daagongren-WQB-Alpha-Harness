---
title: "use opertors like this"
type: forum_insight
permalink: memory/forum_insights/forum_33010564277783_use-opertors-like-this
item_id: 33010564277783
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# use opertors like this

## Observations
- [summary] To use the maximum operator in an Alpha without increasing the field per Alpha, you can normalize the maximum signal across groups or sectors to maintain comparability. For example:

`max_signal = group_max(signal, sector)
normalized_alpha = group_zscore(max_signal, sector)`

This ensures the Alpha remains compact while leveraging the max operator effectively.

Regarding the Genius program, the operator itself does not necessarily carry the same weight as other tie-breaker criteria. Instead, the overall design, efficiency, and performance of the Alpha (e.g., signal strength, turnover) are evaluated holistically. Operators should complement the core logic rather than solely influence outcomes.
- [code_template] `group_max(signal, sector)`
- [code_template] `group_zscore(max_signal, sector)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
