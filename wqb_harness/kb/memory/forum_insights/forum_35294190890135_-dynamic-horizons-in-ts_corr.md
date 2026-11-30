---
title: "⁠Dynamic Horizons in ts_corr"
type: forum_insight
permalink: memory/forum_insights/forum_35294190890135_-dynamic-horizons-in-ts_corr
item_id: 35294190890135
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# ⁠Dynamic Horizons in ts_corr

## Observations
- [summary] Traditional ts_corr(x, y, d) assumes a fixed window, but market regimes shift quickly. What if we adapt the horizon dynamically based on volatility or turnover? Early tests suggest adaptive lookbacks may capture regime changes faster. Curious if others have tried volatility-weighted correlation windows in their alphas.
- [code_template] `ts_corr(x, y, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
