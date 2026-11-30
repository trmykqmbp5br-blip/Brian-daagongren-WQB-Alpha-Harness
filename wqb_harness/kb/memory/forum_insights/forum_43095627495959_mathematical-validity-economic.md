---
title: "Mathematical Validity ≠ Economic Validity: How We Accidentally Create Overfit Alphas"
type: forum_insight
permalink: memory/forum_insights/forum_43095627495959_mathematical-validity-economic
item_id: 43095627495959
votes: 0
tags: [forum, low_sharpe]
---

# Mathematical Validity ≠ Economic Validity: How We Accidentally Create Overfit Alphas

## Observations
- [summary] One of the easiest ways to create a beautiful overfit Alpha in WorldQuant BRAIN is to forget what the data actually represents.

This is a mistake that is easy to make because BRAIN lets us do something dangerous: take almost any numerical field and apply a mathematically valid operator to it.

The expression runs.

The simulation runs.

The Sharpe can look excellent.

And the economic meaning can be completely wrong.

I recently caught myself looking at a field like:

`latest_quarterly_value_update_2`

Type: Matrix, Crowdsourced Estimates

The field represents a timestamp/date indicating when the quarterly value was last updated.

It is not the quarterly value.

It is not earnings growth.

It is not an estimate revision.

It is not a valuation measure.

It is a date.

Now imagine doing:

`ts_zscore(power(latest_quarterly_value_update_2, 0.3), 120)`

There is nothing necessarily wrong with the mathematics.

`power()`
accepts a numerical input.

`ts_zscore()`
accepts a time series.

The expression can therefore be perfectly valid syntactically.

But what exactly is the economic hypothesis?

Why should the 0.3 power of a calendar timestamp predict returns?

It is very easy to get distracted by the backtest and forget that we have essentially asked the market:

"Do stocks whose dates have a particular mathematical shape outperform?"

That is not research.

That is numerical decoration.

The meaningful information in the field is not the magnitude of the date. It is the INFORMATION contained in the date.

For example:

`days_from_last_change(latest_quarterly_value_update_2)`

has a completely different interpretation.

Now we can ask:

How recently was the quarterly value updated?

From there, we can construct hypothes
- [code_template] `ts_zscore(power(latest_quarterly_value_update_2, 0.3), 120)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
