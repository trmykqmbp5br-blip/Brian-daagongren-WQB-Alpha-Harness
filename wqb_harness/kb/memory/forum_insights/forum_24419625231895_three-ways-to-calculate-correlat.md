---
title: "Three ways to calculate correlation"
type: forum_insight
permalink: memory/forum_insights/forum_24419625231895_three-ways-to-calculate-correlat
item_id: 24419625231895
votes: 0
tags: [forum, general]
---

# Three ways to calculate correlation

## Observations
- [summary] Hello there!

Correlation is a crucial analytical tool used in financial modeling. It helps to understand how securities move with respect to each other. Explore ways to calculate correlation.😄

Method 1: Pearson Correlation

Pearson correlation measures the linear relationship between two variables. It's most effective when the variables are normally distributed and the relationship is linear.

Here's the formula: ts_corr(x, y, d)

In this formula, ts_corr(x, y, d) calculates the Pearson correlation between x and y.

Method 2: Spearman Correlation

Unlike Pearson correlation, Spearman correlation doesn't assume normality and bases its calculations on the ranks of variables, not the variables themselves. This approach proves particularly useful when handling ordinal variables or non-linear relationships between variables.

You can calculate Spearman correlation using the group_rank and group_mean operators:

Here's the formula:

`rank_x = group_rank(x, group) rank_y = group_rank(y, group) mean_rank_x = group_mean(rank_x, 1, group) mean_rank_y = group_mean(rank_y, 1, group) stddev_rank_x = group_std_dev(rank_x, group) stddev_rank_y = group_std_dev(rank_y, group) spearman_corr = group_mean((rank_x - mean_rank_x) * (rank_y - mean_rank_y)) / (stddev_rank_x * stddev_rank_y)`

In this formula, group_rank(x, group) and group_rank(y, group) rank the variables within their group. Next, calculate the deviations of these ranks from their mean, multiply them, and get the mean of the results. This process provides the covariance of the ranks. Lastly, divide by the product of the standard deviations of the ranks to get the correlation.

Method 3: Quadrant Count Ratio (QCR)

QCR is a non-parametric method that can capture non-linear relationships, including when the variables are categorical. It divides the x-y plane into four
- [code_template] `ts_corr(x, y, d)`
- [code_template] `group_rank(x, group) rank_y = group_rank(y, group) mean_rank_x = group_mean(rank_x, 1, group) mean_rank_y = group_mean(rank_y, 1, group)`
- [code_template] `group_std_dev(rank_x, group) stddev_rank_y = group_std_dev(rank_y, group) spearman_corr = group_mean((rank_x - mean_rank_x) * (rank_y - mean_rank_y))`
- [code_template] `group_rank(x, group) and group_rank(y, group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
