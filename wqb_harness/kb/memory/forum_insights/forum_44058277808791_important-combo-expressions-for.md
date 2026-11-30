---
title: "important combo expressions for super alpha with their descriptions."
type: forum_insight
permalink: memory/forum_insights/forum_44058277808791_important-combo-expressions-for
item_id: 44058277808791
votes: 0
tags: [forum, concentrated_weight]
---

# important combo expressions for super alpha with their descriptions.

## Observations
- [summary] 1

This expression evaluates to 1 for every Alpha every day. It will weight each selected Alpha equally every day.

stats = generate_stats(alpha); ts_ir(stats.returns, 250)

This expression weights each Alpha by its information ratio from the previous 250 trading days (~1 year).

stats = generate_stats(alpha); innerCorr = self_corr(stats.returns, 500); ic = if_else(innerCorr == 1.0, nan, innerCorr); maxCorr = reduce_max(ic); 1 - maxCorr

This expression weights each Alpha by the maximum correlation with all other selected Alphas over a 2 year period, with more correlated Alphas receiving less weight.
- [code_template] `ts_ir(stats.returns, 250)`
- [code_template] `if_else(innerCorr == 1.0, nan, innerCorr)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
