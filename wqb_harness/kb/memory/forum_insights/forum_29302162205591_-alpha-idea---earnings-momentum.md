---
title: "[Alpha Idea] - Earnings Momentum and Post-Announcement Drift"
type: forum_insight
permalink: memory/forum_insights/forum_29302162205591_-alpha-idea---earnings-momentum
item_id: 29302162205591
votes: 0
tags: [forum, general]
---

# [Alpha Idea] - Earnings Momentum and Post-Announcement Drift

## Observations
- [summary] Signal Concept

Core Hypothesis
: Earnings surprises often lead to delayed price adjustments as investors process new information. Stocks with strong earnings momentum post-announcement are likely to exhibit continued positive or negative drift in returns, depending on the nature of the surprise.

Alpha Signal Framework
:

Earnings Surprise Analysis
:

Use data fields like
EPS surprise
,
earnings growth
, and
revenue growth
to measure deviations from analyst expectations.

Momentum Factor
:

Incorporate momentum operators such as
`ts_delta`
or
`ts_rank`
to quantify the direction and strength of price movements following earnings announcements.

Cross-Sectional Comparison
:

Use operators like
`group_zscore`
or
`group_rank`
to normalize earnings momentum signals within sectors or industries.

Post-Announcement Drift
:

Include rolling correlations between
earnings surprise
and
subsequent returns
over a defined lookback period to capture delayed market reactions.

Example Alpha Expression
:

`alpha = group_zscore(ts_rank(earnings_surprise * ts_delta(close, 5 ), 20 ), industry) * ts_corr(revenue_growth, returns, 10 )`

This Alpha leverages the persistent impact of earnings surprises and aligns with the phenomenon of post-announcement drift, focusing on cross-sectional and momentum-based insights for robust signal generation.

Lo
- [code_template] `group_zscore(ts_rank(earnings_surprise * ts_delta(close, 5 ), 20 ), industry) * ts_corr(revenue_growth, returns, 10 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
