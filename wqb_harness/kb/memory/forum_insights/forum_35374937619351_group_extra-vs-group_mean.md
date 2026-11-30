---
title: "group_extra vs group_mean"
type: forum_insight
permalink: memory/forum_insights/forum_35374937619351_group_extra-vs-group_mean
item_id: 35374937619351
votes: 0
tags: [forum, concentrated_weight]
---

# group_extra vs group_mean

## Observations
- [summary] While
`group_mean(x, group)`
gives the simple average of a variable within a group,
`group_extra(x, weight, group)`
adds nuance by letting you weight observations (e.g., by market cap or liquidity). This is useful because not all stocks in an industry carry equal influence.
Example:
`group_extra(earnings_surprise, mkt_cap, industry)`
emphasizes signals from large-cap firms where earnings news has broader market impact. Compared to equal-weight averaging, this approach often produces more economically significant signals.
👉 Question: Have you found weighted group signals more predictive, or does equal-weight averaging still hold up in practice?
- [code_template] `group_mean(x, group)`
- [code_template] `group_extra(x, weight, group)`
- [code_template] `group_extra(earnings_surprise, mkt_cap, industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
