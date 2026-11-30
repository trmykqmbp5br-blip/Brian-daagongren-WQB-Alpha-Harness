---
title: "How to apply the ts_ function when building Alpha"
type: forum_insight
permalink: memory/forum_insights/forum_34336012356375_how-to-apply-the-ts_-function-wh
item_id: 34336012356375
votes: 0
tags: [forum, general]
---

# How to apply the ts_ function when building Alpha

## Observations
- [summary] Syntax of the function ts_product

`ts_product (x, d)`

x
: Input variable, a time series (e.g., stock price, trading volume…).

d
: Number of days (or time window) over which the product of the values is calculated.

Meaning
The
`ts_product`
function returns the product of the values in the time series
`x`
over the most recent
`d`
days. It’s like multiplying all the values within a rolling window of length
`d`

Example
Suppose you have the following stock price series over 5 days:
`[1.02, 1.03, 1.01, 1.05, 1.04]`

If you use
`ts_product(price, 3)`
on the 5th day, the function will calculate:
- [code_template] `ts_product (x, d)`
- [code_template] `ts_product(price, 3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
