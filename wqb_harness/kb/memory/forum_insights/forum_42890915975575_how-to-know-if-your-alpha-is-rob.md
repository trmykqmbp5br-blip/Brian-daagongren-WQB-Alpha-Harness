---
title: "HOW TO KNOW IF YOUR ALPHA IS ROBUST ENOUGH"
type: forum_insight
permalink: memory/forum_insights/forum_42890915975575_how-to-know-if-your-alpha-is-rob
item_id: 42890915975575
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe]
---

# HOW TO KNOW IF YOUR ALPHA IS ROBUST ENOUGH

## Observations
- [summary] A high Sharpe ratio on a single backtest isn't enough. A robust alpha survives parameter tweaks, maintains performance across market regimes, and avoids over-fitting or single-stock concentration errors.

Core Robustness Indicators

Sub-Universe Consistency:
Check performance across Top 500, 1000, and 3000 universes. A robust alpha stays positive across liquid universe buckets rather than relying on micro-cap illiquidity.

Parameter Perturbation (Sensitivity Test):
Shift lookback windows slightly (e.g., changing
`ts_mean(x, 10)`
to
`12`
or
`8`
). Sudden performance crashes indicate curve-fitting.

Decay & Lag Tolerance:
Test
`decay(alpha, d)`
with
$d \in [2, 10]$
. If performance vanishes after 1–2 days of delay, the signal is overly sensitive to execution timing.

Fitness & Turnover Efficiency:
Target a Fitness score
$> 1.0$
(
$\text{Sharpe} \times \sqrt{\f
- [code_template] `ts_mean(x, 10)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
