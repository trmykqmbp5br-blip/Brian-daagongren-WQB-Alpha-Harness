---
title: "Share your fave volatility measures"
type: forum_insight
permalink: memory/forum_insights/forum_24191553323927_share-your-fave-volatility-measu
item_id: 24191553323927
votes: 0
tags: [forum, concentrated_weight]
---

# Share your fave volatility measures

## Observations
- [summary] Title: Four ways to calculate volatility

Understanding volatility is crucial for risk management and for developing Alphas. Dive into different ways to calculate volatility.😄
Method 1: Standard Deviation of Daily Returns

The most common method to estimate volatility is to calculate the standard deviation of daily returns over a certain period. You can use the `ts_stddev` operator in this method.

Here's the formula: `ts_stddev(returns, d)`

The `ts_stddev(returns, d)` calculates the standard deviation of `returns` over the period specified by `d`. For example, if you want to find the volatility of the past 21 days, you can set `d` as 21.

Method 2: Exponential Weighted Moving Standard Deviation

This method applies more weight to recent observations. You can achieve this by applying a decay factor to your returns before calculating the standard deviation.

Here's the formula: sqrt(ts_decay_exp_window(x^2, d, factor = f) - ts_decay_exp_window(x, d, factor = f)^2)

The ts_decay_exp_window(x^2, d, factor = f) applies an exponential decay to the squares of your returns over the specified duration d with the decay factor f, which generates the mean of the squares.

Similarly, ts_decay_exp_window(x, d, factor = f)^2 applies an exponential decay to your returns, then squares the result to get the square of the mean.

Taking the square root of the difference between these two results gives you the Exponential Weighted Moving Standard Deviation.

Method 3: Parkinson's Volatility

Parkinson's volatility uses high and low prices instead of closing prices, providing a more robust measurement of volatility.

Here's the formula: `sqrt(1/(4*log(2))*ts_mean((log(high/low))^2, d))`

Method 4: Garman-Klass Volatility

Garman-Klass volatility is a more sophistic
- [code_template] `ts_stddev(returns, d)`
- [code_template] `ts_decay_exp_window(x^2, d, factor = f) - ts_decay_exp_window(x, d, factor = f)^2)`
- [code_template] `ts_decay_exp_window(x^2, d, factor = f)`
- [code_template] `ts_decay_exp_window(x, d, factor = f)`
- [code_template] `ts_mean((log(high/low))^2, d))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
