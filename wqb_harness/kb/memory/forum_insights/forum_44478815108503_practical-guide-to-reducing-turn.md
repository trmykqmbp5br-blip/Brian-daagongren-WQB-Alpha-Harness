---
title: "Practical Guide to Reducing Turnover"
type: forum_insight
permalink: memory/forum_insights/forum_44478815108503_practical-guide-to-reducing-turn
item_id: 44478815108503
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, concentrated_weight]
---

# Practical Guide to Reducing Turnover

## Observations
- [summary] Turnover optimization is an important part of alpha research. A signal can have a strong Sharpe, but excessive turnover may reduce its practical attractiveness through higher transaction costs and trading activity.

Here are a few techniques worth experimenting with when trying to reduce turnover while preserving alpha quality.

1. Smooth noisy signals

Time-series smoothing can reduce short-term fluctuations in a signal.

Example:

`rank(ts_mean(your_signal, 5))`

Test different lookback windows rather than assuming a longer window is always better. Excessive smoothing can introduce lag and weaken predictive power.

2. Experiment with simulation decay

Decay can help reduce rapid changes in portfolio positions. Test different settings systematically and compare turnover alongside Sharpe, Fitness, and drawdown.

3. Use turnover-control operators carefully

Operators such as
`hump`
may help limit excessive changes in a signal. For example:

`hump(your_signal, hump=0.01)`

The appropriate parameter depends on the signal and your simulation settings. Verify operator syntax and availability in your BRAIN environment.

4. Investigate the source of turnover

Before adding more operators, determine whether turnover is driven by noisy inputs, short-lived signals, unstable rankings, or interactions between combined signals. Addressing the underlying cause may be more effective than applying additional smoothing.

5. Optimize for robustness, not turnover alone

After every change, compare:

Sharpe and Fitness

Turnover

Sub-universe and out-of-sample performance

Drawdown and weight concentrati
- [code_template] `rank(ts_mean(your_signal, 5))`
- [code_template] `hump(your_signal, hump=0.01)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
