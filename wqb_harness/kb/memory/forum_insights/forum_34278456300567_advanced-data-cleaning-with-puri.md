---
title: "Advanced Data Cleaning with purify(x) in Alpha Construction"
type: forum_insight
permalink: memory/forum_insights/forum_34278456300567_advanced-data-cleaning-with-puri
item_id: 34278456300567
votes: 0
tags: [forum, general]
---

# Advanced Data Cleaning with purify(x) in Alpha Construction

## Observations
- [summary] In alpha research, handling noisy signals and abnormal data points is crucial for building stable and reliable strategies. The
`purify(x)`
function in
Fast Expression
serves as a powerful tool for advanced data cleaning, designed to remove
noise
and
outliers
, ensuring that signals become smoother and more suitable for modeling.

Unlike
`nan_out()`
, which requires explicit threshold settings,
`purify()`
works as an intelligent filter. It identifies and removes outliers based on the
statistical distribution
of the data, often applying techniques such as
standard deviation filtering
or
percentile-based trimming
to refine signals without manual intervention.

Example:

`purify(zscore(log_diff(close)))`

In this example, we first normalize the log-returns of the closing price using
`zscore()`
. Then,
`purify()`
automatically detects and eli
- [code_template] `zscore(log_diff(close)))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
