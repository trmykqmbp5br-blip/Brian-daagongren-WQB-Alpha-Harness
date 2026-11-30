---
title: "Improving Robust Universe Sharpe"
type: forum_insight
permalink: memory/forum_insights/forum_38639843544599_improving-robust-universe-sharpe
item_id: 38639843544599
votes: 0
tags: [forum, high_turnover, low_sharpe, low_robust_universe_sharpe, concentrated_weight]
---

# Improving Robust Universe Sharpe

## Observations
- [summary] Cross-Universe Validation
– Test the alpha in TOP3000 and TOP1000. If Sharpe collapses in the smaller universe, the signal may be overly dependent on microcaps.

Reduce Factor Concentration
– Apply subindustry neutralization. For example, neutralizing a momentum signal can prevent heavy tech-sector bias from distorting results.

Stabilize Signal Construction
– Replace raw returns with
`ts_mean(returns, 5)`
to smooth daily noise and reduce volatility spikes.

Control Turnover
– Add a decay window like
`ts_decay_linear(signal, 10)`
to avoid rapid position flipping that erodes performance.

Balance Component Weights
– If combining value and momentum, scale both with z-score so one doesn’t dominate variance.

Stress Test Regimes
– Check Sharpe during 2020-type volatility periods to ensure resilience under market stress.
- [code_template] `ts_mean(returns, 5)`
- [code_template] `ts_decay_linear(signal, 10)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
