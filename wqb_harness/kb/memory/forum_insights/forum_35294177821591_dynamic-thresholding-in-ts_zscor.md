---
title: "Dynamic Thresholding in ts_zscore"
type: forum_insight
permalink: memory/forum_insights/forum_35294177821591_dynamic-thresholding-in-ts_zscor
item_id: 35294177821591
votes: 0
tags: [forum, general]
---

# Dynamic Thresholding in ts_zscore

## Observations
- [summary] nstead of fixed abs(ts_zscore(x,d)) > 2, thresholds could adapt based on rolling volatility of the zscore itself. This may activate trades only when signals are truly extreme relative to current conditions. Anyone experimented with volatility-normalized thresholds?
- [code_template] `ts_zscore(x,d))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
