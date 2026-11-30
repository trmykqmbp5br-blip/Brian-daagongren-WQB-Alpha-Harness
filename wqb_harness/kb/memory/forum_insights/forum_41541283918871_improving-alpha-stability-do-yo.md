---
title: "Improving Alpha Stability: Do You Rank Before or After Applying Time-Series Operators?"
type: forum_insight
permalink: memory/forum_insights/forum_41541283918871_improving-alpha-stability-do-yo
item_id: 41541283918871
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# Improving Alpha Stability: Do You Rank Before or After Applying Time-Series Operators?

## Observations
- [summary] Hello BRAIN Community,

While experimenting with different Alpha expressions, I've noticed that the order in which we apply operators can significantly influence the final results.

For example, consider these two approaches:

`rank(ts_mean(x, 20))`

`ts_mean(rank(x), 20)`

Although both expressions use the same operators, they often produce different simulation outcomes because the ranking is applied at different stages of the signal generation process.

From my experiments, applying
time-series operators first
and then ranking can sometimes preserve the underlying trend more effectively, while ranking first may help reduce the impact of outliers before the time-series calculation. The better choice often depends on the data field and the market universe.

I'm curious to hear from the community:

What has worked best in your experience?

Do you generally prefer ranking before time-series operators, or after?

Have you observed consistent improvements in Sharpe, turnover, or robustness with one approach over the other?

Looking forward to learning from your experiences and best practices. Happy researching!
- [code_template] `rank(ts_mean(x, 20))`
- [code_template] `ts_mean(rank(x), 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
