---
title: "How to use Correlation Coefficients in Alpha Modeling?"
type: forum_insight
permalink: memory/forum_insights/forum_35290507631895_how-to-use-correlation-coefficie
item_id: 35290507631895
votes: 0
tags: [forum, general]
---

# How to use Correlation Coefficients in Alpha Modeling?

## Observations
- [summary] In financial modeling, correlation coefficients are key tools for analyzing how different securities move relative to one another. Below are three commonly used methods for calculating correlation.

1. Pearson Correlation

Pearson correlation measures the
linear
relationship between two variables. It works best when variables are normally distributed and exhibit linear dependence.

Formula:

`ts_corr (x, y, d)`

Here,
`ts_corr(x, y, d)`
computes the Pearson correlation between
`x`
and
`y`
over a time window of length
`d`

2. Spearman Correlation

Unlike Pearson, Spearman correlation does not assume normality. It is based on
ranks
instead of raw values, making it useful for ordinal data or nonlinear relationships.

You can approximate Spearman correlation using operators like
`group_rank`
and
`group_mean`
- [code_template] `ts_corr (x, y, d)`
- [code_template] `ts_corr(x, y, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
