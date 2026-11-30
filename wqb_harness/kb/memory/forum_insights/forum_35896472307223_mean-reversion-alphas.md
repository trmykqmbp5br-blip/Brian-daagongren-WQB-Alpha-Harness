---
title: "Mean Reversion Alphas"
type: forum_insight
permalink: memory/forum_insights/forum_35896472307223_mean-reversion-alphas
item_id: 35896472307223
votes: 0
tags: [forum, concentrated_weight]
---

# Mean Reversion Alphas

## Observations
- [summary] In WorldQuant Brain, a mean reversion alpha predicts that: Stocks that recently outperformed will underperform soon, and vice versa.It typically uses time-series operators like:

ts_delta()

ts_rank()

ts_zscore()

ts_mean()

rank() and sometimes adds group normalization (e.g., group_neutralize()) or decay.

Simple Mean Reversion Alpha Examples

1️⃣ Basic Price Reversal

alpha = -1 * ts_delta(rank(close), 5)

Idea: Stocks that rose the most in the last 5 days are likely to fall back, and vice versa.
Rationale: Prices revert to mean after short-term overreaction.
Type: Short-term mean reversion
- [code_template] `rank() and sometimes adds group normalization (e.g., group_neutralize())`
- [code_template] `ts_delta(rank(close), 5)`
- [code_template] `ts_zscore(close, 20)`
- [code_template] `rank(ts_delta(close, 5) / ts_mean(volume, 20))`
- [code_template] `ts_mean(close, 20)`
- [code_template] `rank(res)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
