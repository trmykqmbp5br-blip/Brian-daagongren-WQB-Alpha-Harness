---
title: "Types of Mean"
type: forum_insight
permalink: memory/forum_insights/forum_25672361021975_types-of-mean
item_id: 25672361021975
votes: 0
tags: [forum, general]
---

# Types of Mean

## Observations
- [summary] In Alpha research involving time series operators, different types of means—simple, geometric, and harmonic—can be used to analyze data fields, each with unique calculations, advantages, and applications.

Simple Mean

The simple mean, or arithmetic mean, can be calculated using the `ts_sum` or `ts_mean` operator, such as `ts_sum(data field, d)/d` or `ts_mean(data field, d)`, which gives the mean over the last `d` days. For example, `ts_mean(close, 5)` returns the simple mean of closing prices for the past five days.

Advantages
:

Straightforward to compute and effective for symmetric data.

Provides a general measure of central tendency.

Disadvantages
:

Sensitive to outliers, which can skew results. For example, with values `[2, 3, 4, 50, 3, 4, 2]`, the simple mean is 9.71, which is misleading due to the outlier.

Usage
:

Useful for getting an average estimate for values like earnings estimates.

Effective in comparing data field values with historical means, e.g., `trade_when(data field > 2*ts_mean(data field, 22), Alpha, -1)`.

Geometric Mean

The geometric mean can be calculated using the `ts_product` and `signed_power` operators: `signed_power(ts_product(data field, d), 1/d)`. For example, `signed_power(ts_product(close, 5), 1/5)` calculates the geometric mean for the past five days.

Advantages
:

Less sensitive to outliers, making it more robust.

Suitable for periods of high volatility, providing a smoother measure.

Disadvantages
:

More complex to compute.

Cannot be used with zero or negative values.

Usage:

Effective for measuring growth rates over time, e.g., `signed_power(ts_product(growth_rate, 12), 1/12)` for 12-month growth.

Useful for evaluating consi
- [code_template] `ts_sum(data field, d)/d` or `ts_mean(data field, d)`, which gives the mean over the last `d` days. For example, `ts_mean(close, 5)`
- [code_template] `trade_when(data field > 2*ts_mean(data field, 22), Alpha, -1)`
- [code_template] `signed_power(ts_product(data field, d), 1/d)`. For example, `signed_power(ts_product(close, 5), 1/5)`
- [code_template] `signed_power(ts_product(growth_rate, 12), 1/12)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
