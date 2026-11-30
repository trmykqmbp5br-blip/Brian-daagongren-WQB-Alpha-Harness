---
title: "Signal Persistence in Non-Price Data"
type: forum_insight
permalink: memory/forum_insights/forum_36965741043607_signal-persistence-in-non-price
item_id: 36965741043607
votes: 0
tags: [forum, high_turnover]
---

# Signal Persistence in Non-Price Data

## Observations
- [summary] Turnover clustering is often examined through returns, but the concept might extend much further. Sentiment jumps, volume bursts, or other micro-structure shifts may also exhibit their own form of temporal persistence. Tools like ts_corr(x, lagged_x, d) can help reveal whether a signal repeatedly echoes its past or if it’s just random fluctuation.

The real question is whether these clustering patterns in non-price data translate into meaningful predictive power, or if they simply magnify noise without offering real edge.

Has anyone explored this direction or tested such persistence in their alpha research?
- [code_template] `ts_corr(x, lagged_x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
