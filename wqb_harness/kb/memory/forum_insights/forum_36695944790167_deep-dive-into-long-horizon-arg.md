---
title: "Deep Dive Into Long-Horizon Arg-Min Signals"
type: forum_insight
permalink: memory/forum_insights/forum_36695944790167_deep-dive-into-long-horizon-arg
item_id: 36695944790167
votes: 0
tags: [forum, general]
---

# Deep Dive Into Long-Horizon Arg-Min Signals

## Observations
- [summary] Idea:
Exploring long-window
ts_arg_min()
applied to pasteurized analyst and fundamental datasets.

Discussion Prompt:
Has anyone experimented with
ultra-long lookback windows
(1,000–2,000 days) for stability filtering? I’m seeing interesting behavior when combining
arg-min(vec_avg(X))
with
rank(-returns)
Do long-horizon minima better capture
structural valuation troughs
, or do they over-smooth?
Share your thoughts or results!
- [code_template] `vec_avg(X))`
- [code_template] `rank(-returns)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
