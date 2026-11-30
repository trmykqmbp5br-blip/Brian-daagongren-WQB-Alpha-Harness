---
title: "Understanding ts_zscore."
type: forum_insight
permalink: memory/forum_insights/forum_25502968546583_understanding-ts_zscore
item_id: 25502968546583
votes: 0
tags: [forum, general]
---

# Understanding ts_zscore.

## Observations
- [summary] The
Z-Score
, a powerful statistical measure for standardizing data, extends to time-series data as ts_zscore.

How is ts_zscore calculated?

The ts_zscore operator calculates the time-series Z-score. The formula for `ts_zscore` is:

`ts_zscore = (x - ts_mean(x, n)) / ts_stddev(x, n)`

Where:

`x` is the time-series data,

`ts_mean(x, n)` is the moving average over 'n' periods, and

`ts_stddev(x, n)` is the moving standard deviation over 'n' periods.

The `ts_zscore` is a dynamic measure that calculates the Z-score for a data point relative to the mean and standard deviation over a specified 'n' period.

Getting started with ts_zscore.

While ‘ts_zscore’ is a powerful tool, you need to keep a few considerations in mind when using it::

If you apply `ts_zscore` to a constant, the standard deviation will be zero, and the `ts_zscore` will be undefined.

You need to base the choice of 'n' on the frequency of the data. For daily data, you might choose 'n' as 252 (trading days in a year) for a yearly Z-score or 21 (trading days in a month) for a monthly Z-score.

Potential sources of ideas

With a clear understanding of the ts_zscore operator, it's now time to explore its practical applications:

Comparing different data fields.
By calculating the `ts_zscore` for different data fields (like ratios, indicators, or Alphas), you can effectively compare these different measures. For instance, `ts_zscore(x, n) - ts_zscore(y, n)` can give a comparative measure of 'x' and 'y' over 'n' period.

Comparing same data field with different time periods.
You can compare the `ts_zscore` of the same data field using different time
- [code_template] `ts_mean(x, n)) / ts_stddev(x, n)`
- [code_template] `ts_mean(x, n)`
- [code_template] `ts_stddev(x, n)`
- [code_template] `ts_zscore(x, n) - ts_zscore(y, n)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
