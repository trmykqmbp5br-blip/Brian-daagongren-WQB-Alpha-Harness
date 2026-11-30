---
title: "Always-on gates: why greater(ts_mean(x, 20), 0) wrecks fitness and turnover"
type: forum_insight
permalink: memory/forum_insights/forum_43468191405591_always-on-gates-why-greater-ts_
item_id: 43468191405591
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# Always-on gates: why greater(ts_mean(x, 20), 0) wrecks fitness and turnover

## Observations
- [summary] A gate that's TRUE 95% of the time isn't a gate. It's a multiplier with extra steps, and it shows up as turnover you didn't ask for and fitness that never gets off the floor.

I burned a lot of sims on this before I started measuring it. The worst offender in my KOR runs was gating on forum/news volume style fields:

greater(ts_mean(forum_volume, 20), 0)

The best version of that whole family topped out near IS Sharpe 1.06, fitness sat under 1.0, and turnover was routinely past 0.28. Well above the 0.15 I want before I even look at a submission.

The reason is obvious once you say it out loud. That field is a positive count. Its 20-day mean is above zero for basically every name, every day. The boolean is on for essentially 100% of name-days, so it conditions nothing and just adds a noisy rebalancing leg on top of whatever core you had.

Measure the duty cycle before you trust any boolean

Simulate the bare boolean as the alpha. Not the gated core, just the boolean:

greater(ts_mean(volume / adv20, 20), 0)

Read the long count against the universe on the IS summary. That ratio is the duty cycle: the fraction of name-days the gate is actually on. Rules I use now:

• On more than ~85% of name-days: always-on. Cut it or replace it.
• On less than ~10% of name-days: you've built an event filter, not a regime. That can work, but decay won't save you from its turnover.
• Any boolean comparing a mathematically positive quantity (a ratio, a count, a level) against 0 is a tautology. That trap catches people constantly.

What a real gate looks like

You want one tail of the distribution, not a threshold parked near zero or near the median. Cross-sectional regime, one side at a time:

greater(ts_rank({x}, 120), 0.66)

less(ts_rank({x}, 120), 0.34)

Note the lookback: 120, not 20. A 20-day ts_rank flips constantly and you've rebuilt the turnover problem with a nicer name. Long lookbacks
- [code_template] `ts_mean(x, 20), 0)`
- [code_template] `ts_mean(forum_volume, 20), 0)`
- [code_template] `ts_mean(volume / adv20, 20), 0)`
- [code_template] `ts_rank({x}, 120), 0.66)`
- [code_template] `ts_rank({x}, 120), 0.34)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
