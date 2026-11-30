---
title: "Analysis of the function add(x, y) in Fast Expression and its practical applications"
type: forum_insight
permalink: memory/forum_insights/forum_34265612466839_analysis-of-the-function-add-x
item_id: 34265612466839
votes: 0
tags: [forum, general]
---

# Analysis of the function add(x, y) in Fast Expression and its practical applications

## Observations
- [summary] The function
`add(x, y)`
in Fast Expression is used to sum two time series,
`x`
and
`y`
. Functionally, it is equivalent to the operation
`x + y`
, but
`add()`
offers more flexibility when handling missing values through the option
`filter = false`
. When
`filter = true`
, the function skips elements with missing data in either series, ensuring result integrity. By default,
`filter = false`
preserves the entire length of the series, replacing missing values with NaN.

In alpha design,
`add()`
is often applied to combine different signals or to create composite variables that enhance model stability.

Example alpha
:

`rank ( add ( returns , delta( close , 5 )))`

This expression adds current returns to the 5-day price change, then ranks the result. The idea is to merge signals from both past prices and current returns to identify stocks with strong two-way momentum. It is a simple yet effective way to enrich alpha model inputs.
- [code_template] `rank ( add ( returns , delta( close , 5 )))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
