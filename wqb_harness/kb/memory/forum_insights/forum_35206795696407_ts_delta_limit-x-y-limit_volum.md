---
title: "ts_delta_limit(x, y, limit_volume=0.1)"
type: forum_insight
permalink: memory/forum_insights/forum_35206795696407_ts_delta_limit-x-y-limit_volum
item_id: 35206795696407
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# ts_delta_limit(x, y, limit_volume=0.1)

## Observations
- [summary] What it does

It
restricts
how much the
position signal

`x`
can change from one date to the next.

The maximum allowed change is a
fraction (
`limit_volume`
) of
`y`

`limit_volume`
ranges between
0 and 1

Key Points

x
= your Alpha signal (positions or weights).

y
= the baseline you compare against.

Often set to
adv20
,
volume
, or
turnover-related data

Can also be a
constant
(e.g., 1).

limit_volume
= thr
- [code_template] `ts_delta_limit(x, y, limit_volume=0.1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
