---
title: "Hump: A Simple and Powerful Operator to Manage Turnover"
type: forum_insight
permalink: memory/forum_insights/forum_34476675331991_hump-a-simple-and-powerful-oper
item_id: 34476675331991
votes: 0
tags: [forum, high_turnover]
---

# Hump: A Simple and Powerful Operator to Manage Turnover

## Observations
- [summary] A common challenge in alpha design is
turnover
. Too much trading eats into performance through transaction costs and slippage. The
`hump`
operator offers a simple way to keep it in check.

`hump(x, hump = 0.01)`
smooths out small fluctuations in a signal so that trading only happens when there is a
meaningful move
. Minor daily noise does not trigger trades, which keeps turnover low and helps improve
after cost performance

Think of it as a
filter
:

If today’s change is smaller than the hump threshold → stick with yesterday’s value.

If the change is larger → adjust gradually, limiting how much the signal can move.

Example (Price-based signal):

`hump (- ts_delta (close, 5 ), hump = 0.00001 )`

Avoids unnecessary trades caused by tiny 5-day price shifts.

Example (Fundamentals):
- [code_template] `hump(x, hump = 0.01)`
- [code_template] `hump (- ts_delta (close, 5 ), hump = 0.00001 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
