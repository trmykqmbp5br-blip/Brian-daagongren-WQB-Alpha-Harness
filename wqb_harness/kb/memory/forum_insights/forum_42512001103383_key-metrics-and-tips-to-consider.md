---
title: "KEY METRICS AND TIPS TO CONSIDER BEFORE SUBMITTING AN ALPHA"
type: forum_insight
permalink: memory/forum_insights/forum_42512001103383_key-metrics-and-tips-to-consider
item_id: 42512001103383
votes: 0
tags: [forum, high_turnover, low_sharpe, self_correlation]
---

# KEY METRICS AND TIPS TO CONSIDER BEFORE SUBMITTING AN ALPHA

## Observations
- [summary] 1. Universe Robustness

Your alpha must generate returns from a diverse, liquid set of stocks, not just a lucky handful of volatile micro-caps.

Neutralize Size:
Use
`vector_neut(signal, cap)`
to mathematically remove the small-cap premium.

Standardize by Peer Group:
Use
`group_rank(signal, subindustry)`
to evaluate stocks purely against their direct competitors.

Enforce Liquidity:
Factor in Average Daily Volume (
`adv20`
) to ensure capital flows toward highly tradable assets.

2. Alpha Quality and Tradability

A high gross Sharpe ratio in a backtest is meaningless if the alpha cannot be traded profitably in the real world.

Control Turnover:
Keep turnover between 5% and 25%. High turnover destroys profits through transaction costs (slippage and commissions).

Smooth the Signal:
Apply
`ts_decay_linear(signal, 10)`

after
ranking the raw data to reduce daily noise and stabilize your trading frequency.
- [code_template] `vector_neut(signal, cap)`
- [code_template] `group_rank(signal, subindustry)`
- [code_template] `ts_decay_linear(signal, 10)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
