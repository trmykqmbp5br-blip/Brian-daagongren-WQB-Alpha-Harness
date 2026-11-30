---
title: "How to handle high-turnover data fields and reduce turnover effectively?"
type: forum_insight
permalink: memory/forum_insights/forum_39539049334807_how-to-handle-high-turnover-data
item_id: 39539049334807
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# How to handle high-turnover data fields and reduce turnover effectively?

## Observations
- [summary] High turnover is one of the most common "alpha killers" on Brain. You might find a signal with a brilliant Sharpe ratio, only to watch it fail out-of-sample because it demands buying and selling the entire portfolio every two days.

To tame erratic signals and reduce transaction costs, you need to apply
time-series smoothing
. Here are the most effective operators and techniques to bring your turnover down to acceptable levels:

Use Decay Operators:
Apply to smooth out daily spikes

`1.ts_decay_linear(x,d)`

2.
`ts_decay_exp(x,252) 3.ts_decay_linear(x,d)`

These are the most effective tools, as they keep recent data relevant while dampening volatility.

Apply Moving Averages:
Use

`ts_mean`

for steady, equal-weighted smoothing, or
`ts_median`
to ignore single-day extreme outliers.

Add a Delay:
Use
- [code_template] `ts_decay_linear(x,d)`
- [code_template] `ts_decay_exp(x,252) 3.ts_decay_linear(x,d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
