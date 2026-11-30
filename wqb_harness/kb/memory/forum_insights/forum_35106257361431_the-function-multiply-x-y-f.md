---
title: "The function multiply(x, y, …, filter = false) in Fast Expression"
type: forum_insight
permalink: memory/forum_insights/forum_35106257361431_the-function-multiply-x-y-f
item_id: 35106257361431
votes: 0
tags: [forum, concentrated_weight]
---

# The function multiply(x, y, …, filter = false) in Fast Expression

## Observations
- [summary] The function
multiply(x, y, …, filter = false)
in Fast Expression performs multiplication across multiple input data series, equivalent to
`x * y * …`
. While it’s one of the most basic operations, it plays a very flexible role in alpha design. Multiplication allows you to combine signals in a linearly weighted manner or create interactions between factors such as momentum, volatility, and liquidity. In many cases,
multiply()
is used to adjust the strength of one signal based on another factor.

The parameter
`filter = false`
ensures that the data length remains consistent even if one of the series contains missing values (NaN), instead of dropping the entire data row. This is crucial in large-scale modeling environments.

Example:

`multiply(rank(returns), zscore(volume))`

This expression multiplies the rank of returns with the z-score of trading volume, thereby giving more weight to stocks that have good returns and are experiencing unusual trading activity. Therefore,
multiply()
is not just a simple multiplication function but also a tool for combining financial meaning across multiple input variables.
- [code_template] `rank(returns), zscore(volume))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
