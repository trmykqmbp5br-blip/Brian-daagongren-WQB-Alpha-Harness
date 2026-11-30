---
title: "Why Does Turnover Matter in Alpha Research?"
type: forum_insight
permalink: memory/forum_insights/forum_43314528535831_why-does-turnover-matter-in-alph
item_id: 43314528535831
votes: 0
tags: [forum, high_turnover]
---

# Why Does Turnover Matter in Alpha Research?

## Observations
- [summary] A signal can have attractive returns and still be difficult to use if it changes positions too frequently.

Turnover
describes how much the portfolio's positions change over time. Higher turnover generally means more frequent trading activity.

For example, imagine an alpha that changes its preferred stocks dramatically every day. Even if the signal performs well in a simulation, frequent trading can make it less practical.

What can influence turnover?

Short lookback windows

Highly reactive datasets

Noisy signals

Sudden changes in rankings

Lack of smoothing

A simple research idea:

Compare two versions of the same signal:

`rank(ts_delta(close, 5))`

and

`rank(ts_mean(ts_delta(close, 5), 10))`

The second expression applies smoothing to the daily change. It may behave differently because the signal is less directly tied to one day's movement.

But be careful:
Smoothing is not automatically better. It may also reduce responsiveness and weaken the signal.

The goal is not simply to minimize turnover. The goal is to find a reasonable balance between
signal strength, stability, and trading activity

What have you learned about the relationship between turnover and performance?
- [code_template] `rank(ts_delta(close, 5))`
- [code_template] `rank(ts_mean(ts_delta(close, 5), 10))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
