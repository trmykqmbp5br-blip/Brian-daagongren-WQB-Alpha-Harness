---
title: "Regime Detection Using Volatility Memory"
type: forum_insight
permalink: memory/forum_insights/forum_37337533773079_regime-detection-using-volatilit
item_id: 37337533773079
votes: 0
tags: [forum, general]
---

# Regime Detection Using Volatility Memory

## Observations
- [summary] Instead of using raw volatility levels, I’ve started tracking
how long ago volatility peaked
using
`ts_arg_max(vol, N)`
Stocks that recently exited high-vol regimes behave very differently from those in prolonged calm periods.
This has helped separate true mean-reversion from false breakouts.
The signal works best when ranked cross-sectionally.
- [code_template] `ts_arg_max(vol, N)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
