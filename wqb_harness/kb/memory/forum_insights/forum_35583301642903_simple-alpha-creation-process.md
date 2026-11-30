---
title: "simple alpha creation process"
type: forum_insight
permalink: memory/forum_insights/forum_35583301642903_simple-alpha-creation-process
item_id: 35583301642903
votes: 0
tags: [forum, low_sharpe]
---

# simple alpha creation process

## Observations
- [summary] Pick a Hypothesis:
Start simple. For example: "I believe stocks that were strong performers in the last six months, but are slightly oversold in the last five days, will continue their rally."

Translate to Data:
This requires a long-term momentum signal (
ts_rank(returns,120)
) and a short-term mean-reversion filter (
ts_rank(−returns,5)
).

Combine and Test:
Multiply these signals and test the resulting Sharpe Ratio and correlation.
- [code_template] `ts_rank(returns,120)`
- [code_template] `ts_rank(−returns,5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
