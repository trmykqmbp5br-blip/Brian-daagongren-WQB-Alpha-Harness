---
title: "Practical & Proven Tips to Reduce Production Correlation"
type: forum_insight
permalink: memory/forum_insights/forum_35742730334487_practical-proven-tips-to-reduc
item_id: 35742730334487
votes: 0
tags: [forum, general]
---

# Practical & Proven Tips to Reduce Production Correlation

## Observations
- [summary] Tips: Diversify Alpha Families

Don’t just use similar mean-reversion or momentum ideas. Mix signal types.

Family

Examples

Price Reversion

`-ts_delta(close,1)`

Momentum

`ts_rank(close,20)`

Volume

`ts_delta(volume,5)`

Fundamental

`ebitda/revenue`
,
`roic`
,
`fcf_growth`

Sentiment

`news_sentiment`
,
`analyst_rating_change`
- [code_template] `ts_delta(close,1)`
- [code_template] `ts_rank(close,20)`
- [code_template] `ts_delta(volume,5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
