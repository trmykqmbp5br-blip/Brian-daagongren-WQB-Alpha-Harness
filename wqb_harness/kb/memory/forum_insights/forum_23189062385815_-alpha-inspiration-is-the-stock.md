---
title: "[Alpha Inspiration] Is the Stock in trending?"
type: forum_insight
permalink: memory/forum_insights/forum_23189062385815_-alpha-inspiration-is-the-stock
item_id: 23189062385815
votes: 0
tags: [forum, general]
---

# [Alpha Inspiration] Is the Stock in trending?

## Observations
- [summary] Alpha idea:

The above graph is a movement screen-shot of a stock. And those lines with color are linear moving average price in different time-window, for example 20-days moving average. Investors may want to participate into the stock when there is a trend and stay out of the market when there is no trend.

And it can be seen that when the stock is in trending, it short-term direction is in line with its relatively long-term price trend (represented by, i.e. 20-days moving average price)

BRAIN Implementation:

`ts_regression(close, ts_mean(close,20), 280, lag = 0, rettype = 6)`

ts_regression() operator
can return different key result from a regression analysis. For return type 6, it returns the R^2 between the X and Y. For this Alpha, if one stock's short-term trend is in line with the 20-day moving average, the R^2 would be high.

Question/Improvement Hint

Can use log() or winsorize() to reduce extreme value.

The Alpha did not take care the down trend properly, think how to fix this.
- [code_template] `ts_regression(close, ts_mean(close,20), 280, lag = 0, rettype = 6)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
