---
title: "Best operators for aggressive correlation reduction below 0.50"
type: forum_insight
permalink: memory/forum_insights/forum_42395314595863_best-operators-for-aggressive-co
item_id: 42395314595863
votes: 0
tags: [forum, self_correlation]
---

# Best operators for aggressive correlation reduction below 0.50

## Observations
- [summary] From my own personal experience; If your target is self-correlation below 0.50, these are among the strongest choice.

ts_arg_max()

ts_arg_min()

kth_element()

vec_choose()

signed_power()

ts_av_diff()

ts_quantile()

group_rank()

group_zscore()

trade_when()

For WorldQuant BRAIN submissions, combining one timing operator (ts_arg_max or ts_arg_min), one nonlinear transform (signed_power or ts_quantile), and one group operator (group_rank or group_neutralize) is often more effective at reducing self-correlation than repeatedly applying rank() or ts_mean().
- [code_template] `rank() or ts_mean()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
