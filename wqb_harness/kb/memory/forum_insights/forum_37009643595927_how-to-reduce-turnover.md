---
title: "How to reduce turnover"
type: forum_insight
permalink: memory/forum_insights/forum_37009643595927_how-to-reduce-turnover
item_id: 37009643595927
votes: 0
tags: [forum, high_turnover]
---

# How to reduce turnover

## Observations
- [summary] Understanding the
`hump`
Operator in Alpha Creation

The
`hump(x, hump = 0.01)`
operator is a
turnover-control
tool. Its core purpose is to
limit how much and how fast an alpha signal can change from one period to the next

What it does

`hump`
caps small, noisy fluctuations in a signal by restricting the
magnitude of day-to-day changes
. If the change in the signal is within the hump threshold (e.g., 0.01), the operator smooths it out. Only changes larger than this threshold are allowed to pass through meaningfully.

In simple terms:

It prevents your alpha from over-reacting to minor noise.

Why it matters

Rapid signal changes lead to:

High turnover

Higher transaction costs

Lower real-world performance

By dampening unnecessary movements,
`hump`
helps convert a “theoretically good” alpha into a
more tradab
- [code_template] `hump(x, hump = 0.01)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
