---
title: "Using quantile() in Alpha Modeling"
type: forum_insight
permalink: memory/forum_insights/forum_34251897197335_using-quantile-in-alpha-modeli
item_id: 34251897197335
votes: 0
tags: [forum, general]
---

# Using quantile() in Alpha Modeling

## Observations
- [summary] The
`quantile()`
operator in WorldQuant BRAIN calculates the quantile of a data series. It’s a simple but powerful tool for normalization, grouping, and detecting extremes in quantitative models.

How it works:

`x`
: input series (price, volume, ratios, etc.)

`q`
: quantile level between 0 and 1 (e.g., 0.25, 0.5, 0.75)

Examples:

`quantile(x, 0.5)`
→ median

`quantile(x, 0.25)`
→ first quartile (Q1)

`quantile(x, 0.75)`
→ third quartile (Q3)

Applications in Alpha:

Normalization:
scale different data to the same range

Outlier detection:
use Q1 and Q3 to spot unusual values

Grouping
- [code_template] `quantile(x, 0.5)`
- [code_template] `quantile(x, 0.25)`
- [code_template] `quantile(x, 0.75)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
