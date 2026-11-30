---
title: "[Discussion] Understanding Alpha Expressions Through Applied Economics"
type: forum_insight
permalink: memory/forum_insights/forum_35291214839959_-discussion-understanding-alpha
item_id: 35291214839959
votes: 0
tags: [forum, general]
---

# [Discussion] Understanding Alpha Expressions Through Applied Economics

## Observations
- [summary] Hey everyone,

I wanted to share a breakdown of this expression:

`Group_rank ( ts_zscore ( ts_delta ( divide (assets, cap), 2 ), 20 ), subindustry)`

1️⃣ Step-by-step meaning

assets / cap:
Measures asset size relative to market valuation. High ratio = large assets but low valuation. Low ratio = small assets but high valuation. ⚠️ Must adjust by industry since asset-heavy (real estate) ≠ asset-light (tech).

ts_delta(..., 2):
Tracks changes over 2 periods. Positive = assets ↑ or market cap ↓. Negative = assets ↓ or cap ↑.

ts_zscore(..., 20):
Standardizes the signal over 20 days. Z > 2 = strong positive shift, Z < -2 = strong negative shift.

Group_rank
- [code_template] `ts_zscore ( ts_delta ( divide (assets, cap), 2 ), 20 ), subindustry)`
- [code_template] `ts_delta(..., 2)`
- [code_template] `ts_zscore(..., 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
