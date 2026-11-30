---
title: "How to Improve Investability Constrained Sharpe in ASI"
type: forum_insight
permalink: memory/forum_insights/forum_42052219027991_how-to-improve-investability-con
item_id: 42052219027991
votes: 0
tags: [forum, high_turnover, low_sharpe, low_sub_universe_sharpe]
---

# How to Improve Investability Constrained Sharpe in ASI

## Observations
- [summary] Investability Constrained Sharpe drops hardest when an alpha's edge leans on positions that are hard to actually execute at scale — here are a few things that have helped:

Use longer lookback windows.
Short, highly reactive windows (e.g., 10-day) tend to chase fast-moving signals in less liquid names, which stress-test poorly once trading constraints kick in. Lengthening the window reduces reactivity and often improves both turnover and investability simultaneously.

Add a liquidity tilt.
A term like
`ts_rank(vwap/close, 40)`
explicitly favors more liquid, easily tradable names — this has consistently helped close liquidity-driven gaps across Sub-universe and Investability metrics alike.

Apply subindustry (not just industry) neutralization.
Finer-grained grouping spreads exposure more evenly across smaller peer sets, reducing concentration in a handful of names that may be liquid on paper but thin in practice.

Watch turnover closely.
High turnover (approaching your upper threshold) often signals the alpha needs fast repositioning into names that can't absorb it — smoothing the signal (via
- [code_template] `ts_rank(vwap/close, 40)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
