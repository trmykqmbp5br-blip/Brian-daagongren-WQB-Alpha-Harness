---
title: "Operators used to reduce turnover"
type: forum_insight
permalink: memory/forum_insights/forum_44734752518039_operators-used-to-reduce-turnove
item_id: 44734752518039
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# Operators used to reduce turnover

## Observations
- [summary] Operators that can help reduce turnover

A signal may have good predictive power, but if it changes too frequently, trading costs can reduce its overall attractiveness. Below are several operators that can be used to reduce turnover.

1.
`ts_target_tvr_decay(x, lambda_min=0, lambda_max=1, target_tvr=0.1)`

Tunes
`ts_decay`
to achieve a specified turnover target within the given optimization weight range.

2.
`ts_target_tvr_hump(x, lambda_min=0, lambda_max=1, target_tvr=0.1)`

Tunes
`hump`
to achieve a specified turnover target within the given optimization weight range.

3.
`ts_target_tvr_delta_limit(x, y, lambda_min=0, lambda_max=1, target_tvr=0.1)`

Tunes
`ts_delta_limit`
to achieve a specified turnover target. The scaling of both
`x`
and
`y`
is important. The
`y`
input can be
`adv20`
, a volume-related field or a constant.

4.
`hump(x, hump=0.01)`

Limits the amount and magnitude of changes in the input, helping to reduce turnover by preventing unnecessary daily adjustments.

5.
`trade_when(x, y, z)`

Changes alpha values only when a specified condition is met and keeps previous values otherwise. It can also close positions through an exit condition. This is useful for controlling when trades are executed.

6.
`jump_decay(x, d, sensitivity=0.5, force=0.1)`

Helps deal with unusually large jumps in the current
- [code_template] `ts_target_tvr_decay(x, lambda_min=0, lambda_max=1, target_tvr=0.1)`
- [code_template] `ts_target_tvr_hump(x, lambda_min=0, lambda_max=1, target_tvr=0.1)`
- [code_template] `ts_target_tvr_delta_limit(x, y, lambda_min=0, lambda_max=1, target_tvr=0.1)`
- [code_template] `hump(x, hump=0.01)`
- [code_template] `trade_when(x, y, z)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
