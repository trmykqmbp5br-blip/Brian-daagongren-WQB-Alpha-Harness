---
title: "Detail of skewness operator"
type: forum_insight
permalink: memory/forum_insights/forum_28136934645655_detail-of-skewness-operator
item_id: 28136934645655
votes: 0
tags: [forum, general]
---

# Detail of skewness operator

## Observations
- [summary] CoSkewness Definition:-

CoSkewness is the third standardized cross central moment that measures the relationship between the skewness of two time series. In simpler terms, it quantifies how the skewness (asymmetry) of two time series (like stock volume and returns) interact over time.

CoSkewness Formula:

CoSkewness(y, x) = Σ[(y_i - ȳ) * (x_i - x̄)²] / (n * σ_y * σ_x²)

Where:-
y_i and x_i are the individual data points for the two time series (volume and returns).
ȳ and x̄ are the means of the y (volume) and x (returns) time series.
σ_y and σ_x are the standard deviations of the y (volume) and x (returns) time series.
n is the number of data points.

This formula essentially measures how changes in one time series (like volume) affect the skewness of the other time series (like returns) over time.

Positive CoSkewness:-
If the CoSkewness is positive, it indicates that when the returns distribution is positively skewed (more large positive returns), the volume distribution also tends to be positively skewed (i.e., there are more days with extreme high volumes).

Negative CoSkewness:-

If the CoSkewness is negative, it suggests that when the returns distribution is negatively skewed (more large negative returns), the volume distribution is likely to be negatively skewed (i.e., there are more days with extremely low volumes).

Near Zero CoSkewness:-
If the CoSkewness is close to zero, it suggests that there is no significant relationship between the skewness of the volume and the skewness of returns. That is, volume changes do not tend to correlate with skewed returns in a predictable way.

ts_co_skewness(volume, returns, 20);

The function will calculate the skewness of both volume and returns over these 20 days. It will then compute the CoSkewness, which quantifies h
- [code_template] `ts_co_skewness(volume, returns, 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
