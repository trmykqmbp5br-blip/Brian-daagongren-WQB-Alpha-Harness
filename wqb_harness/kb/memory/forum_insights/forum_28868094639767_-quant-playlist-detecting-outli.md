---
title: "[Quant Playlist] Detecting Outliers in Real Market Data"
type: forum_insight
permalink: memory/forum_insights/forum_28868094639767_-quant-playlist-detecting-outli
item_id: 28868094639767
votes: 0
tags: [forum, general]
---

# [Quant Playlist] Detecting Outliers in Real Market Data

## Observations
- [summary] Detecting Outliers in Real Market Data

In this post, we will collect real stock price data and apply various outlier detection techniques (IQR, Z-Score, LOF, Isolation Forest) to identify anomalies.

1. Data Collection and Preprocessing

Using the
`yfinance`
library, we collect stock price data and calculate returns based on it.

`import yfinance as yf
import pandas as pd

# Data collection
ticker = "AAPL" # Apple stock
data = yf.download(ticker, start="2018-01-01", end="2023-01-01")["Close"]

# Calculate returns
returns = data.pct_change().dropna()
returns.name = "Returns"

print("Returns Head:\n", returns.head())`

2. Outlier Detection Using IQR (Interquartile Range)

The IQR method detects outliers based on quartiles. It is a simple statistical technique that considers data outside the IQR range as outliers.

`# Calculate IQR
Q1 = returns.quantile(0.25)
Q3 = returns.quantile(0.75)
IQR = Q3 - Q1

lower_bound = Q1 - 1.5 * IQR
upper_bound = Q3 + 1.5 * IQR

# Detect outliers
outliers_iqr = returns[(returns < lower_bound) | (returns > upper_bound)]

# Print dates and values of outliers
print("IQR Outliers:")
for date, value in outliers_iqr.items():
print(f"Date: {date}, Outlier Value: {value}")`

3. Outlier Detection Using Z-Score

The Z-Score method measures how many standard deviations a data point is away from the mean. Typically, values where Z>3Z > 3 or Z<−3Z < -3 are considered outliers.

`from scipy.stats import zscore

# Calculate Z-Score
z_scores = zscore(returns)
outliers_zscore = returns[abs(z_scores) > 3]

# Print dates and values of outliers
print("Z-Score Outliers:")
for date, value in outliers_zscore.items():
print(f"Date: {date}, Outlier Value: {value}")`

4. Outlier Detection Using LOF (Local
- [code_template] `quantile(0.25)`
- [code_template] `quantile(0.75)`
- [code_template] `zscore(returns)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
