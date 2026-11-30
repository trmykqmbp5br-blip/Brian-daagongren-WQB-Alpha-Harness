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

smooths rapid changes.

Decay must be an integer ≥ 0, and more is not always better.

Step 4: Decay liquid and illiquid stocks separately.

Liquid names can take faster decay and illiquid names slower:

`ts_decay_linear(signal,5)*rank(volume*close) + ts_decay_linear(signal,10)*(1-rank(volume*close))`

Step 5: Add a slow fundamental anchor.

If Fitness is low because returns are weak, blend in a slow-moving fundamental signal with a small weight.

Step 6: Smooth the inputs.

Backfill NaN gaps so values don’t flicker in and out.

Gate your trades, decay thoughtfully, and anchor with slow data.

Let us try this Quants.
- [code_template] `trade_when(volume > adv20, signal, -1)`
- [code_template] `ts_decay_linear(signal,5)`
- [code_template] `ts_decay_linear(signal,5)*rank(volume*close) + ts_decay_linear(signal,10)*(1-rank(volume*close))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
