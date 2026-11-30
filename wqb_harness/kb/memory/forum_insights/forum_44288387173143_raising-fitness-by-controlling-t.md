---
title: "Raising Fitness by Controlling Turnover"
type: forum_insight
permalink: memory/forum_insights/forum_44288387173143_raising-fitness-by-controlling-t
item_id: 44288387173143
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight]
---

# Raising Fitness by Controlling Turnover

## Observations
- [summary] Sharpe looks fine but Fitness is stuck below 1.0? Don’t scrap the idea.

Fitness is usually a turnover problem, and turnover can be tuned.

Step 1: Know your targets.

Aim for

Sharpe ≥ 1.25, Fitness ≥ 1.0, and Turnover between 1% and 70%
Fitness rewards returns and penalizes excess turnover.

Step 2: Use trade_when.

It lets the alpha trade only when an event or condition is true, and hold otherwise.

This is one of the best turnover reducers we have.

`trade_when(volume > adv20, signal, -1)`

Step 3: Add decay carefully.

A small decay such as

`ts_decay_linear(signal,5)`

smooths rapid chan
- [code_template] `trade_when(volume > adv20, signal, -1)`
- [code_template] `ts_decay_linear(signal,5)`
- [code_template] `ts_decay_linear(signal,5)*rank(volume*close) + ts_decay_linear(signal,10)*(1-rank(volume*close))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
