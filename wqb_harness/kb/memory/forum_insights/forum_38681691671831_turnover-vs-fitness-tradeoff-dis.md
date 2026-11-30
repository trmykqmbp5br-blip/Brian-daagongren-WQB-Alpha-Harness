---
title: "Turnover vs Fitness Tradeoff Discussion"
type: forum_insight
permalink: memory/forum_insights/forum_38681691671831_turnover-vs-fitness-tradeoff-dis
item_id: 38681691671831
votes: 0
tags: [forum, high_turnover, low_fitness]
---

# Turnover vs Fitness Tradeoff Discussion

## Observations
- [summary] Title:
Managing Turnover Without Killing Alpha Strength

I’ve noticed many high-Fitness alphas suffer from excessive turnover penalties.

Some techniques I’m testing:

`ts_rank()`
instead of
`rank()`

Applying smoothing operators

Conditional logic to reduce signal flipping

Example structure:

ts_rank(signal, 120)

What are your best methods for:
- [code_template] `ts_rank(signal, 120)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
