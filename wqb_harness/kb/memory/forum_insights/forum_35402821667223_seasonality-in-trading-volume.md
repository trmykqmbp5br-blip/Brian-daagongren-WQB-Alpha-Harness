---
title: "Seasonality in Trading Volume"
type: forum_insight
permalink: memory/forum_insights/forum_35402821667223_seasonality-in-trading-volume
item_id: 35402821667223
votes: 0
tags: [forum, general]
---

# Seasonality in Trading Volume

## Observations
- [summary] Using
`ts_mean(volume, 252)`
as a baseline, I tested deviations in seasonal trading patterns. Stocks with abnormal Q4 volumes relative to yearly averages often showed predictive drift. Curious: have you embedded seasonality directly into alphas, or do you treat it as context for filtering?
- [code_template] `ts_mean(volume, 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
