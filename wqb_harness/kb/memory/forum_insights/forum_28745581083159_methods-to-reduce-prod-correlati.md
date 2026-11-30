---
title: "Methods to Reduce Prod Correlation of Superalphas"
type: forum_insight
permalink: memory/forum_insights/forum_28745581083159_methods-to-reduce-prod-correlati
item_id: 28745581083159
votes: 0
tags: [forum, high_turnover]
---

# Methods to Reduce Prod Correlation of Superalphas

## Observations
- [summary] Superalphas are generally highly correlated and so it is difficult for them to pass prod corr test. In this post I am sharing my ways of reducing prod corr of superalphas.

Reduction in prod corr of superalpha can be done by following methods:

1) Experimenting with selection expression and smoothing the selection of alphas by using (*). Selecting some of the best alpha by specifying conditions for turnover, selecting latest alphas etc. can help reducing prod corr also and may increase the performance.

2) Experimenting with combo expression: Using various other alpha statistics, other than returns, and utilizing other operators.Forming meaningful expressions from alpha statistics can help reduce prod corr. Operators like ts_kurtosis(), ts_mean(), etc also works great and can reduce the prod corr.Also using various cross-sectional operators like hump to reduce turnover can help.

3) Experimenting with the number of days and neutralization settings can also help reduce prod corr. But be careful with decay, optimal choice of decay is less than 6.

These are the methods that I use to get my submittable superalphas.

You are encouraged to share your methods in the comment section.
- [code_template] `ts_kurtosis(), ts_mean()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
