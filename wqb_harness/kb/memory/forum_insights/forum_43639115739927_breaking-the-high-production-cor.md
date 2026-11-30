---
title: "Breaking the High Production Correlation Wall: Moving Beyond Linear Subtraction"
type: forum_insight
permalink: memory/forum_insights/forum_43639115739927_breaking-the-high-production-cor
item_id: 43639115739927
votes: 0
tags: [forum, low_fitness, low_sharpe, self_correlation]
---

# Breaking the High Production Correlation Wall: Moving Beyond Linear Subtraction

## Observations
- [summary] Passing Sharpe and Fitness cutoffs only to hit a wall on high production correlation (
`prod_correlation > 0.7`
) is one of the most frustrating bottlenecks on WorldQuant Brain. In most cases, the issue comes down to an over-reliance on basic linear rank subtraction.

The Root Cause: Standard Rank Subtraction

A default workflow for many researchers is subtracting or adding two percentile-ranked signals—like
`rank(signal_A) - rank(signal_B)`
or
`ts_rank(A, 252) - ts_rank(B, 252)`
. Because linear rank subtraction is so widely used across Brain, these structures end up sharing massive factor variance with existing production Alphas.

The Fix: Factor Orthogonalization & Group Neutralization
</
- [code_template] `rank(signal_A) - rank(signal_B)`
- [code_template] `ts_rank(A, 252) - ts_rank(B, 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
