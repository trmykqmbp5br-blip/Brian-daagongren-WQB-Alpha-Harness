---
title: "Best alpha strategies ..booster vs supporting fields..for beginners"
type: forum_insight
permalink: memory/forum_insights/forum_43683603894551_best-alpha-strategies-booster
item_id: 43683603894551
votes: 0
tags: [forum, general]
---

# Best alpha strategies ..booster vs supporting fields..for beginners

## Observations
- [summary] Supporting fields

Price/volume:

`close`
,
`adv20`
— captures price movement and liquidity.

Fundamental + analyst:
earnings-related field + analyst estimate — combines valuation with expectations.

Model + analyst:
model signal + analyst forecast — combines independent predictive information.

Risk + price:
risk field +
`close`
— combines risk behavior with market movement.

Boosters

`rank()`
— standardizes stocks cross-sectionally.

`ts_rank(...,63)`
— captures relative historical positioning.

`ts_zscore(...,63)`
— measures how unusual the current value is.

<
- [code_template] `ts_rank(...,63)`
- [code_template] `ts_zscore(...,63)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
