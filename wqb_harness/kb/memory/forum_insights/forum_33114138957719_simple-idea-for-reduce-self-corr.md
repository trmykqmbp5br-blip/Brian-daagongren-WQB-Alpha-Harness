---
title: "Simple Idea For Reduce Self-Correlation"
type: forum_insight
permalink: memory/forum_insights/forum_33114138957719_simple-idea-for-reduce-self-corr
item_id: 33114138957719
votes: 0
tags: [forum, self_correlation]
---

# Simple Idea For Reduce Self-Correlation

## Observations
- [summary] Mix Different Factor Types,

Like

based (momentum, volatility),Fundamental (ROE, earnings growth),Alternative data (web traffic, ESG scores),Sentiment (news, analyst upgrades)

Use Different Time Horizons

Mix short-term (e.g., 2-day to 5day price change) with long-term (as 1-year earnings growth).

Time horizon mismatch lowers the chance that signals move together.

Feature Transformations

Apply different transformations: z-scores, ranks, volatility-adjusted returns, etc.

Example: use rank(ts_delta(x,5)) alongside zscore(ts_mean(x,20))

This spreads information across different statistical lenses.

De-meaning or Residualization

Remove overlapping effects by residualizing one factor against another:

This orthogonalizes the signal, lowering self-correlation and multicollinearity.

Cross-sectional Combination

Combine signals using cross-sectional ranks, rather than absolute values. This helps smooth persistent autocorrelation in levels.

Diversify Data Sources

Use datasets from independent sources Don't just use variations of price.
- [code_template] `rank(ts_delta(x,5)) alongside zscore(ts_mean(x,20))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
