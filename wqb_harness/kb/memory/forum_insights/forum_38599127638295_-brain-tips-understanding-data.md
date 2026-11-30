---
title: "[BRAIN TIPS] Understanding Data Field Natures in Alpha Research"
type: forum_insight
permalink: memory/forum_insights/forum_38599127638295_-brain-tips-understanding-data
item_id: 38599127638295
votes: 0
tags: [forum, high_turnover]
---

# [BRAIN TIPS] Understanding Data Field Natures in Alpha Research

## Observations
- [summary] When building Alphas, a common hidden pitfall is treating all data fields as if they were of the same “type.” In reality, fields differ by scale, unit, direction, rawness, stability (e.g., price vs volume, per-share vs per-dollar, level vs change), etc. Intelligent Alpha design might start with matching the operator to the nature of the data.

Below are practical principles and examples you may start using in both - human research and when designing machine research.

First Case: Per Share vs Per Volume vs Absolute Fields

Examples:

-   Per-share: eps, dividend_per_share

-   Per-volume / per-turnover: metrics normalized by volume, ADV, or turnover

-   Absolute: market_cap, total_debt, sales, volume

Why different treatment?

-   Per-share fields are already size-adjusted; they’re better suited to cross-sectional comparisons without further scaling by size.

-   Absolute fields are skewed (for example, large vs small caps), so you often need log transforms and normalization before ranking.

-   Volume-related fields tend to be noisy, non-stationary, and heavy-tailed, so they often need smoothing and robustness operations.

Template ideas could be:

-   When using per-share and absolute fields together, convert one into a compatible scale first.

Example one: You may convert dollar into per-share before combining with per-share fundamentals

per_share_x = convert(x, mode="dollar2share")

Example two: When using absolute size fields (market_cap), you may try scaling:

Trying: Log and normalize large positive fields

size_log   = log(market_cap)

size_z     = zscore(size_log)

size_alpha = -rank(size_z)

Operators used: log, zscore, rank

Second Case: Levels vs Changes vs Volatility of a Field

A single data
- [code_template] `zscore(size_log)`
- [code_template] `rank(size_z)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
