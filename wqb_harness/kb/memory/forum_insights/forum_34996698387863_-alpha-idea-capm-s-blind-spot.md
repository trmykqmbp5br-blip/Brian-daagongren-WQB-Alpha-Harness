---
title: "[Alpha Idea] CAPM's Blind Spot"
type: forum_insight
permalink: memory/forum_insights/forum_34996698387863_-alpha-idea-capm-s-blind-spot
item_id: 34996698387863
votes: 0
tags: [forum, general]
---

# [Alpha Idea] CAPM's Blind Spot

## Observations
- [summary] The model only cares about two things: mean and variance. It completely ignores the risk of extreme events ("fat tails") and the asymmetry of returns (
skewness
). In reality, investors hate sudden crashes (negative skewness) and are willing to pay a "premium" to avoid them.

The Alpha Opportunity:
This risk premium—the compensation investors demand for holding stocks with high "crash risk"—is a source of Alpha that CAPM completely misses. We can quantify this risk and build a strategy around it.

Implementation (Example):

`# 1. Calculate historical skewness # Using daily returns over the past quarter (60 trading days) historical_skewness = ts_skewness(daily_returns, 60) # 2. Create the Alpha signal # Hypothesis: The more negatively skewed a stock is, the riskier it is perceived to be, # and the worse it will perform. Therefore, our signal is directly proportional to skewness. # Positive skew (good) -> Buy. Negative skew (bad) -> Sell. alpha_signal = historical_skewness # 3. Smooth the signal to reduce noise final_alpha = ts_mean(alpha_signal, 20)`

Building a More Defensive Portfolio:
By systematically shorting negatively skewed stocks, your Alpha may exhibit better defensive characteristics during market downturns, potentially improving its overall performance profile.
- [code_template] `ts_skewness(daily_returns, 60)`
- [code_template] `ts_mean(alpha_signal, 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
