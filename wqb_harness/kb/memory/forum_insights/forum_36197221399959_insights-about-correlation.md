---
title: "Insights about Correlation"
type: forum_insight
permalink: memory/forum_insights/forum_36197221399959_insights-about-correlation
item_id: 36197221399959
votes: 0
tags: [forum, general]
---

# Insights about Correlation

## Observations
- [summary] Financial modeling uses
correlation coefficients
as an important analytical tool to understand how different securities move in relation to each other. Below are three common methods for calculating correlation coefficients.

1. Pearson Correlation

The
Pearson correlation
measures the
linear relationship
between two variables. This method works best when the variables follow a normal distribution and have a linear relationship.

Formula:
ts_corr(x, y, d)

Here,
ts_corr(x, y, d)
computes the Pearson correlation between
x
and
y
over a time window
d

2. Spearman Correlation

Unlike Pearson correlation,
Spearman correlation
does not assume normal distribution. It is based on the
ranks
of the variables rather than their actual values. This method is particularly useful when dealing with ordinal variables or
nonlinear relationships

You can use the
group_rank
and
group_mean
operators to calculate Spearman correlation:

Formula:

rank_x = group_rank(x, group)

rank_y = group_rank(y, group)

mean_rank_x = group_mean(rank_x, 1, group)

mean_rank_y = group_mean(rank_y, 1, group)

stddev_rank_x = group_std_dev(rank_x, group)

stddev_rank_y = group_std_dev(rank_y, group)

spearman_corr = group_mean((rank_x - mean_rank_x) * (rank_y - mean_rank_y), group) / (stddev_rank_x * stddev_rank_y)

In this formula,
group_rank(x,
- [code_template] `ts_corr(x, y, d)`
- [code_template] `group_rank(x, group)`
- [code_template] `group_rank(y, group)`
- [code_template] `group_mean(rank_x, 1, group)`
- [code_template] `group_mean(rank_y, 1, group)`
- [code_template] `group_std_dev(rank_x, group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
