---
title: "[BRAIN TIPS] Using Ts_regression Operator"
type: forum_insight
permalink: memory/forum_insights/forum_14101290059671_-brain-tips-using-ts_regression
item_id: 14101290059671
votes: 0
tags: [forum, concentrated_weight]
---

# [BRAIN TIPS] Using Ts_regression Operator

## Observations
- [summary] Regression analysis is a statistical method used in finance to study the linear
relationship
between two or more variables. As an example, we will apply regression analysis to study the relationship between close price and volume weighted average price (VWAP).

VWAP is a measure of the average price of a stock traded throughout the day, taking into account both the price and volume of shares trades. In other words, VWAP gives more weight to trades that occur at higher volumes as they tend to be more significant in terms of market impact.

Alpha Idea

A regression analysis between the close price and VWAP of a stock can provide insight into the relationship between the variables. Suppose our hypothesis is that a positive relationship between close price and VWAP suggests that stock is in strong demand, as VWAP is rising along with close price. While a negative relationship may suggest that the stock is in weaker demand, as the VWAP is declining as the close price rises. We can use ts_regression operator to estimate the
beta coefficient
between close and VWAP, taking 5 variables as inputs: (dependent variable, independent variable, time window, lag, and rettype).

Following the above steps an alpha could be:
ts_regression(close, vwap, 4, lag = 0, rettype = 2)

Close price is the dependent variable that we want to predict, VWAP is the independent variable, 4 days is the time window for which we want to run the regression, and 0 means that there is no lag in the VWAP to predict the close price, lastly rettype = 2 means that we want the beta coefficient (β) as the output.

Other Rettype Values

If we seek to get other parameters as the output, we can use these “rettype” argument values :

-   &nb
- [code_template] `ts_regression(close, vwap, 4, lag = 0, rettype = 2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
