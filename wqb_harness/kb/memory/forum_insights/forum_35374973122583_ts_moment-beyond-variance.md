---
title: "ts_moment Beyond Variance"
type: forum_insight
permalink: memory/forum_insights/forum_35374973122583_ts_moment-beyond-variance
item_id: 35374973122583
votes: 0
tags: [forum, general]
---

# ts_moment Beyond Variance

## Observations
- [summary] `ts_moment(x, d, k)`
generalizes statistical moments. While k=2 gives variance, higher values capture skewness (k=3) and kurtosis (k=4).
Example:
`ts_moment(returns, 60, 3)`
flags asymmetry in return distributions, which may indicate behavioral biases. These higher moments can add depth beyond mean-variance frameworks.
👉 Question: Have you successfully used higher-moment features in alpha design, or do they add too much noise?
- [code_template] `ts_moment(x, d, k)`
- [code_template] `ts_moment(returns, 60, 3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
