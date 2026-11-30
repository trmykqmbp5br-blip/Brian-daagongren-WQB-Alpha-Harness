---
title: "improving alphas"
type: forum_insight
permalink: memory/forum_insights/forum_40884480636311_improving-alphas
item_id: 40884480636311
votes: 0
tags: [forum, low_fitness, low_sharpe, concentrated_weight, self_correlation]
---

# improving alphas

## Observations
- [summary] After hundreds of simulations and iterations, here are the patterns I've discovered that consistently produce quality alphas:

1. ts_zscore(252) is underrated
Wrapping a model field with
`rank(ts_zscore(field, 252))`
can jump Sharpe from 0.99 → 1.92 with zero additional datasets. Always try this before adding new fields.

2. Keep it minimal — max 3 datasets
Every time I added more than 3 datasets, performance dropped. The best alphas I built used 2–3 fields maximum. Overfitting is real.

3. Analyst fields work best raw
Wrapping analyst datasets with operators often hurts performance. Using them raw as boosters at 0.10–0.15 weight consistently lifted Sharpe and Fitness without breaking other metrics.

4. Self-correlation  biggest enemy
Even a great alpha fails if it looks too similar to submitted ones. Swapping one field for a different domain dataset is usually enough to push self-corr below 0.70.

5. trade_when is a Fitness scalpel
When Fitness is stuck at 0.85–0.99, wrapping with
`trade_when(ts_rank(ts_std_dev(returns, 20), 63) > 0.5, sig`
- [code_template] `ts_zscore(252)`
- [code_template] `rank(ts_zscore(field, 252))`
- [code_template] `trade_when(ts_rank(ts_std_dev(returns, 20), 63)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
