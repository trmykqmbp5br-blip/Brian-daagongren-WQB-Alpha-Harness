---
title: "Using Turnover as an Informational Signal"
type: forum_insight
permalink: memory/forum_insights/forum_37337539805207_using-turnover-as-an-information
item_id: 37337539805207
votes: 0
tags: [forum, high_turnover]
---

# Using Turnover as an Informational Signal

## Observations
- [summary] Turnover is usually treated as a cost, but it also contains information.
Sudden turnover spikes often coincide with regime transitions or signal breakdown.
I’ve experimented with filtering trades when
`ts_std(turnover, N)`
exceeds a threshold.
This reduced drawdowns without explicitly lowering exposure.

Has anyone used turnover dynamics directly inside alpha logic?
- [code_template] `ts_std(turnover, N)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
