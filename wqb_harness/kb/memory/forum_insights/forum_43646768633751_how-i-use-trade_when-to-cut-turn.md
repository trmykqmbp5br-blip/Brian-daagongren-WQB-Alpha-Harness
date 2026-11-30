---
title: "How I use trade_when to cut turnover and improve signal quality (with a worked example)"
type: forum_insight
permalink: memory/forum_insights/forum_43646768633751_how-i-use-trade_when-to-cut-turn
item_id: 43646768633751
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# How I use trade_when to cut turnover and improve signal quality (with a worked example)

## Observations
- [summary] Turnover is one of the most common reasons an otherwise good alpha fails or scores poorly on Fitness. One of the most useful tools for fixing it is trade_when, but it's easy to use without fully understanding what the third argument does. Here's how I think about it, plus a few practical checks.

How the three arguments work

trade_when(trigger, alpha, exit)

- If trigger > 0, the alpha updates to the new values.
- If exit > 0, the positions are closed (values become NaN).
- If neither fires, yesterday's values are held.

Using -1 as the third argument means the exit condition never fires, so you hold indefinitely. That's the standard "only update on the event, otherwise carry forward" pattern.

A simple example

trade_when(ts_rank(volume, 20) > 0.9, rank(-returns), -1)

The idea: price reversion tends to be stronger after abnormal volume, so we only reset positions on those days instead of trading every day. This is an illustration, so test it and tune the threshold yourself.

Why it works

1. Lower turnover. You only trade when the event fires, which reduces costs and helps Fitness.
2. Better signal quality. Gating a decent signal with the right event often lifts Sharpe too, because you skip days when the signal is mostly noise. Try the same signal with and without the trigger to see which effect you're getting.

Things to watch out for

- Coverage. If the event is rare, few instruments will be active, which can hurt Sharpe and fail coverage or concentration checks. If coverage is thin, loosen the threshold or combine two related events.
- Stale positions. Held values can drift away from current conditions. A real exi
- [code_template] `trade_when(trigger, alpha, exit)`
- [code_template] `trade_when(ts_rank(volume, 20) > 0.9, rank(-returns), -1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
