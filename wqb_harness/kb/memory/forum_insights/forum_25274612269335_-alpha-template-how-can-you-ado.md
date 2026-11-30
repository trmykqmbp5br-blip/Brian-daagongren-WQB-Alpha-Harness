---
title: "[Alpha Template] How can you adopt CAPM to other data"
type: forum_insight
permalink: memory/forum_insights/forum_25274612269335_-alpha-template-how-can-you-ado
item_id: 25274612269335
votes: 0
tags: [forum, general]
---

# [Alpha Template] How can you adopt CAPM to other data

## Observations
- [summary] Today, I want to share with you a template idea rooted in the traditional
Capital Asset Pricing Model (CAPM)
. In the CAPM framework, it removes market factor-induced returns through time-series linear regression 📉.
For those unfamiliar with the idea of templates, please refer to this post:
【Alpha Template Collections】- Continuously Update – WorldQuant BRAIN
Expressed in BRAIN Expression, it looks like this:

ts_regression(returns, group_mean(returns, ts_mean(cap, 21), 252, rettype=0))

This expression returns the part of returns in a time series that may be unexplained by the market average. Using this expression alone tend to create Alphas similar to classic Reversion signals. However, you can extend this idea of "finding values that unexplained by group averages" to a wide variety of data. Let us simplify the rewrite:

data = winsorize(ts_backfill(
<data>
, 63), std=4.0);
data_gpm = group_mean(data, log(ts_mean(cap, 21)), sector);
resid = ts_regression(data, data_gpm, 252, rettype=0);
resid

This template retains the abstract idea of the original expression but expands it to any data type, with a few noteworthy adjustments:

Basic data preprocessing in the first line, including back-filling and trimming extreme values ✂️.

When calculating group averages in the second line, use sectors instead of the market, and choose
- [code_template] `ts_regression(returns, group_mean(returns, ts_mean(cap, 21), 252, rettype=0))`
- [code_template] `group_mean(data, log(ts_mean(cap, 21)), sector)`
- [code_template] `ts_regression(data, data_gpm, 252, rettype=0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
