---
title: "Some of my learnings"
type: forum_insight
permalink: memory/forum_insights/forum_17542707569815_some-of-my-learnings
item_id: 17542707569815
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight]
---

# Some of my learnings

## Observations
- [summary] I have been using BRAIN platform from last 10 to 15 days now, I would like to share some of my learnings which might help newly joined users to start creating profitable alphas.

- After achieving min sharpe and fitness, improve returns

- consider using rank, ts_rank, zscore and ts_zscore to remove outliers

- Momentum Alphas
- BRAIN platform are set to long-short neutral setting, makes it harder to capture momentum signal compared to long-only alphas
- Use trade_when() or conditional operators
- Set neutralization to "None"
- Less volatile stocks perform well in momentum Alphas
- Use liquid universe like TOP500
- Volatility can be captured when using datasets from “Systematic Risk Metrics”

- Using hump operation
- Each instrument could have a variable threshold based on liquidity/market-cap/volatility of the stock
- Can use single threshold value for a group (subindustry/sector/custom group).
- Increasing the threshold values either uniformly or not uniformly after ranking the instruments on the basis of a few factors (market-cap/volatility) can help.

- Evaluating new datasets
- Simulate the below expression in “None” neutralization and decay 0 setting
- datafield

- Weight Test Failure
- Test is ought to fail when number of stocks is < 10
- Use rank(), group_rank(), zscore, scale to handle the outliers
- Use ts_backfill() or group_backfill() to increase the number of tradable stocks

- Alpha Development Cycle
- Alpha idea → Finding operators and data → Simulate → Revise

- Working on News Dataset
-
- [code_template] `rank(), group_rank()`
- [code_template] `ts_backfill() or group_backfill()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
