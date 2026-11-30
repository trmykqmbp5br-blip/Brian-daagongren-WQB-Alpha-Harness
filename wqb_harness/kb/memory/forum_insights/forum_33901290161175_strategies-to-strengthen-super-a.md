---
title: "Strategies to Strengthen Super Alpha Stability and After-Cost Performance"
type: forum_insight
permalink: memory/forum_insights/forum_33901290161175_strategies-to-strengthen-super-a
item_id: 33901290161175
votes: 0
tags: [forum, high_turnover, low_sharpe, low_sub_universe_sharpe]
---

# Strategies to Strengthen Super Alpha Stability and After-Cost Performance

## Observations
- [summary] Hi everyone,

I've been experimenting heavily with
Super Alpha construction
and would love to share a few insights—and hear from others too.

🔹
Observations from My Side:

Operators vs. No Operators in Super Alpha:
Sometimes, Super Alphas built
without
additional smoothing or complex operators surprisingly outperform operator-heavy ones. But I’ve also seen cases where using
`ts_backfill`
,
`ts_decay_exp_window`
, or
`group_neutralize(..., subindustry)`
helps stabilize and improve
after-cost Sharpe

Power Pool Optimization:
I’ve been working on reducing redundancy across signals using
`self_corr`
and
`prod_corr`
filters. Keeping correlations below 0.2–0.3 while mixing styles (e.g., combining sentiment + value + volatility) has shown promise in increasing
out-of-sample consistency

After-Cost Sharpe Improvements:
I found that dampening turnover spikes using
`ts_target_tvr_delta_limit`
or
`tradewhen`
while ensuring high coverage on liquid stocks plays a crucial role. Also started turning ON MaxTrade for ASI-region signals recently—early results look promising.

🔍
Questions for the community:

Do you prefer building Super Alphas with simpler components or using many long-memory operators?

How do you personally control correlation when working with 10+ base alphas?

Any techniques you use to improve sub-universe performance, especially in small-cap or high-vol regions?

Let’s share and refine ideas together!
- [code_template] `group_neutralize(..., subindustry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
