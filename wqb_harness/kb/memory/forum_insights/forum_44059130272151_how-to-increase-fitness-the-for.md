---
title: "How to increase Fitness: the formula, and the levers that actually move it"
type: forum_insight
permalink: memory/forum_insights/forum_44059130272151_how-to-increase-fitness-the-for
item_id: 44059130272151
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight]
---

# How to increase Fitness: the formula, and the levers that actually move it

## Observations
- [summary] "How do I increase the fitness of my alpha?" comes up often. Most answers list operators. I think it is easier once you look at the formula, because it tells you exactly which levers work and which do nothing.

The formula

`Fitness = Sharpe x sqrt( |Returns| / max(Turnover, 0.125) )`

Three things follow from it.

1. Sharpe is the strongest lever

Fitness scales one-to-one with Sharpe. Raising Sharpe from 1.6 to 2.0 raises fitness by 25%. Any honest Sharpe improvement (better signal, better neutralization, removing a noisy leg) is the first thing to try.

2. Turnover only matters above 12.5%

The max(Turnover, 0.125) term means turnover below 12.5% costs you nothing. If your alpha trades at 8%, slowing it further does not help fitness at all.

Above 12.5%, turnover hurts with a square root: halving turnover from 25% to 12.5% multiplies fitness by about 1.41. Ways to lower it:

Raise the decay setting a little (watch Sharpe).

Smooth only the fast leg: ts_decay_linear(fast_leg, 5) or ts_mean(fast_leg, 3) instead of the whole expression.

Use hump() or trade_when() to skip small position changes.

Slower data: rank against a longer history window.

3. Returns matter through a square root

Doubling returns multiplies fitness by about 1.41. Returns rise when the alpha takes larger positions in the names where the signal is strongest:

signed_power(x, 1.5) or a similar transform concentrates weight in the tails.

A looser truncation (e.g. 0.08 instead of 0.05) lets strong names carry more weight, but watch the concentrated-weight check.

Remove legs that dilute the signal without adding Sharpe.

A worked example

Sharpe 1.6, returns 4%, turnover 20%: fitness = 1.6 x sqrt(0.04/0.20) = 0.72 (fails).

Smooth the fast leg so turnover drops to 12.5%: 1.6 x sqrt(0.04/0.125) = 0.91.

Concentra
- [code_template] `ts_decay_linear(fast_leg, 5) or ts_mean(fast_leg, 3)`
- [code_template] `hump() or trade_when()`
- [code_template] `signed_power(x, 1.5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
