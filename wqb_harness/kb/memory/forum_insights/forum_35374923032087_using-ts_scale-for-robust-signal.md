---
title: "Using ts_scale for Robust Signals"
type: forum_insight
permalink: memory/forum_insights/forum_35374923032087_using-ts_scale-for-robust-signal
item_id: 35374923032087
votes: 0
tags: [forum, concentrated_weight]
---

# Using ts_scale for Robust Signals

## Observations
- [summary] The
`ts_scale(x, d)`
operator rescales signals to a fixed range (e.g., -1 to 1) over a rolling window. This reduces distortions from large outliers and makes signals more comparable across time.
Example: Scaling momentum ratios before ranking helps prevent a single spike from dominating weights. ts_scale is especially useful in datasets with high volatility.
👉 Question: Do you use ts_scale mainly for preprocessing or as a final step before ranking?
- [code_template] `ts_scale(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
