---
title: "Data Preprocessing Part I: Handling Outliers"
type: forum_insight
permalink: memory/forum_insights/forum_27283484246295_data-preprocessing-part-i-handl
item_id: 27283484246295
votes: 0
tags: [forum, concentrated_weight]
---

# Data Preprocessing Part I: Handling Outliers

## Observations
- [summary] Data preprocessing is essential before creating robust Alpha strategies. This involves understanding the data structure, detecting anomalies like inconsistent data types, varying units, missing data, outliers, and the frequency of data updates. In this post, we focus specifically on managing outliers—extreme data points that can distort an alpha’s performance by leading to weight concentration on a few stocks. Here, we present methods for handling outliers in alpha research, with expressions and numerical examples to illustrate their impact.

1. Ranking

The Rank operator ranks the value of the input data for a given stock among all instruments and returns float numbers equally distributed between 0.0 and 1.0.

Expression:

`rank(datafield)`

Example:
Given
`x = [4, 3, 6, 100, 2]`
, the outlier is
`100`

Ranking transforms the data as follows:
`rank(x) = [0.5, 0.25, 0.75, 1, 0]`

This redistributes the extreme value of
`100`
down to
`1`
(the highest rank), balancing the portfolio by preventing any single stock (e.g., the one with
`100`
) from dominating.

Advantages:

Ensures no single value dominates the portfolio.

Preserves relative ordering of stocks.

Disadvantages:

May oversimplify data relationships by focusing solely on rankings.

2. Truncation

Truncation limits the weight a stock can hold by capping values based on a percentage of the total.

Expression:

`truncate(datafield, maxPercent=0.5)`

Example:
Given
`x = [4, 7, 20, 100, 2]`
and
`maxPercent = 0.5`
, the sum is
`133`
50% of
`133`
is
`66.5`
, so values larger than
`66.5`
are truncated.

New values:
- [code_template] `rank(datafield)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
