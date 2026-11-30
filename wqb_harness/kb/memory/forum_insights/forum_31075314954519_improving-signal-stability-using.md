---
title: "Improving Signal Stability Using Volatility-Normalized Alphas"
type: forum_insight
permalink: memory/forum_insights/forum_31075314954519_improving-signal-stability-using
item_id: 31075314954519
votes: 0
tags: [forum, high_turnover]
---

# Improving Signal Stability Using Volatility-Normalized Alphas

## Observations
- [summary] Hello everyone,

Recently, I’ve been experimenting with stabilizing my alpha signals using volatility normalization. One simple adjustment significantly reduced both turnover and drawdown across multiple regions.

🔍
Concept
:
Instead of using raw price or return-based signals, I normalized them using a short-term rolling standard deviation to adjust for recent volatility shocks.

📌
Basic Formula
:

`alpha = ts_delta (close, 5 ) / ts_std_dev (close, 10 )`

✅
Why It Helps
:

Smoother signals → reduced turnover

Better risk-adjusted performance

More robust across different market regimes

🔧
Enhancements
:

Apply group_zscore by sector or industry to enhance relative
- [code_template] `ts_delta (close, 5 ) / ts_std_dev (close, 10 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
