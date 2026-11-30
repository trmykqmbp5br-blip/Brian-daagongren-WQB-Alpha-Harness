---
title: "How To Reduce Turnover in GLB Region"
type: forum_insight
permalink: memory/forum_insights/forum_44306509221911_how-to-reduce-turnover-in-glb-re
item_id: 44306509221911
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight]
---

# How To Reduce Turnover in GLB Region

## Observations
- [summary] Reducing turnover in the GLB region while maintaining Sharpe and Fitness involves four steps:

first,

identify the causes of high turnover in the original alpha;
second,
test
`ts_decay_linear`
,
`ts_mean`
, and
`ts_backfill`
to determine how each affects signal stability;
third
, experiment with short historical windows to reduce unnecessary changes without making the signal too slow to respond to market movements

example, try ts_backfill(x,20,k=1) works well when signal donot a very high turnover; and
fourth
, compare turnover, Sharpe, and Fitness against the original alpha to select the best-performing version.

The essence of testing these operators is to understand which method best suits a specific signal.
`ts_decay_linear`
smooths changes by weighting historical observations,
`ts_mean`
reduces short-term fluctuations through averaging, and
`ts_backfill`
addresses missing data using historical values. Testing different short windows helps identify the most appropriate approach for lowering turnover while preserving predictive strength and overall alpha performance.
- [code_template] `ts_backfill(x,20,k=1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
