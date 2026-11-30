---
title: "WHAT IS CORRELATION? HOW IS IT MADE AS LOW AS POSSIBLE?"
type: forum_insight
permalink: memory/forum_insights/forum_42298372002199_what-is-correlation-how-is-it-m
item_id: 42298372002199
votes: 0
tags: [forum, concentrated_weight]
---

# WHAT IS CORRELATION? HOW IS IT MADE AS LOW AS POSSIBLE?

## Observations
- [summary] In basic correction is similarity , to start with we have self, power pool and  prod correlation, self corr is how similar does your alpha looks to each other, power pool in how your pool alpha look similar and in prod is how other consultants alphas look similar to each other.

The best way to do away corr is try to make your alpha less similar to each other, have different ideas, for example dirty water can be made clean by continuously adding clean water or if you continue adding clear water to colored water it will eventually become clear but is you continue adding color it will be more dirty.

Applies in quant for example try ts_rank(x,d) x is data field d is a look back check corr, next try q=ts_rank(x,d)+rank(x); say if over weighted try ts_backfill(q,d), this way you will understand the corr and how to do away with it.
- [code_template] `ts_rank(x,d) x is data field d is a look back check corr, next try q=ts_rank(x,d)+rank(x)`
- [code_template] `ts_backfill(q,d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
