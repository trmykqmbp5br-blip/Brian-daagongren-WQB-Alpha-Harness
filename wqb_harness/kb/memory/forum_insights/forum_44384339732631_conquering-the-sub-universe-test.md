---
title: "Conquering the Sub-Universe Test and Elevating the 2-Year Sharpe"
type: forum_insight
permalink: memory/forum_insights/forum_44384339732631_conquering-the-sub-universe-test
item_id: 44384339732631
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe, concentrated_weight]
---

# Conquering the Sub-Universe Test and Elevating the 2-Year Sharpe

## Observations
- [summary] A common frustration is watching an alpha print a massive In-Sample Sharpe and pass the TOP3000 ladder, only to instantly fail the Sub-Universe or 2-Year Sharpe tests. These two metrics act as the ultimate filters against structural overfitting, separating genuine market anomalies from localized illusions.

Conquering the Sub-Universe Test (The Liquidity Filter)
The Sub-Universe test (evaluating TOP1000, TOP500, and TOP200) ruthlessly exposes alphas that rely on illiquid micro-caps to generate returns

Eradicate Size Biases:
Multipliers like
`1/rank(cap)`
,
`1/price`
, or
`1/volume`
artificial
- [code_template] `rank(cap)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
