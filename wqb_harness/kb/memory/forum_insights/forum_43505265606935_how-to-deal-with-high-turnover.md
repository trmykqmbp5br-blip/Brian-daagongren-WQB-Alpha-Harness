---
title: "HOW TO DEAL WITH HIGH TURNOVER - USING EXPLICIT OPERATORS (explained in lay mans terms)"
type: forum_insight
permalink: memory/forum_insights/forum_43505265606935_how-to-deal-with-high-turnover
item_id: 43505265606935
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight, low_margin]
---

# HOW TO DEAL WITH HIGH TURNOVER - USING EXPLICIT OPERATORS (explained in lay mans terms)

## Observations
- [summary] Your alpha can have a good IS score, high Sharpe, reasonable margin, good returns, and an okay return to drawdown ratio, yet still have a turnover problem.

Beginners and even experts like me (sometimes) often fix this by trying different lookbacks or perhaps increasing decay( and I am not tryna dismiss you guys) . Cos well that works, but it is mostly trial and error.
Here is the simpler way to think about turnover operators.

Section 1

`Basic smoothing`

ts_mean

Template

`ts_mean({signal}, {days})`

Averages the signal over the last number of days.

It reduces day to day noise because every day gets equal weight.

The downside is lag. You cannot tell it to achieve a specific turnover.

ts_decay_linea
r

Template

`ts_decay_linear({signal}, {days})`

Gives more weight to recent days and less to older days.

It reacts faster than ts_mean while still reducing noise.

But turnover reduction is only indirect. If the signal keeps flipping, turnover can remain high.

Both are standard base operators available to all consultants.

Section 2 ( HERE IS WHERE IT GETS  EVEN MORE INTERESTING STAY LOCKED IN)

The three target turnover operators

Important access note

ts_target_tvr_decay, ts_target_tvr_hump, and ts_target_tvr_delta_limit
are Genius tier operators.

They are not available to everyone.

Even consultants who have access often struggle with them because they look similar but control turnover in very different ways.

ts_target_tvr_decay

Template

`ts_target_tvr_decay({signal}, lambda_min=0, lambda_max=1, target_tvr=0.1)`

Uses continuous exponential decay.

You give it a target turnover, such as 0.1 for 10 percent, and it solves for the decay needed to reach
- [code_template] `ts_mean({signal}, {days})`
- [code_template] `ts_decay_linear({signal}, {days})`
- [code_template] `ts_target_tvr_decay({signal}, lambda_min=0, lambda_max=1, target_tvr=0.1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
