---
title: "Turnover and how to lower turnover"
type: forum_insight
permalink: memory/forum_insights/forum_43963658764439_turnover-and-how-to-lower-turnov
item_id: 43963658764439
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight]
---

# Turnover and how to lower turnover

## Observations
- [summary] *Turnover* is your activity / cost metric.

*Definition:*

&gt; `Daily Turnover = Dollar Trading Volume / Book Size` averaged over the simulation window.

Book Size is $10M in simulation. If you trade $1M worth of stocks in a day, turnover = 10%. If you flip your whole portfolio, turnover = 100%+.

Platform rules:
- *Hard check for submission:* `1% &lt; Turnover &lt; 70%`. Too low fails too — it means you're not trading.
- *Fitness check:* This is where turnover really hurts. BRAIN scores you on: c8fb
Fitness = Sharpe * sqrt( |Returns| / max(Turnover, 0.125) )
The `max(Turnover, 0.125)` is a f
- [code_template] `ts_decay_linear(signal, 10)`
- [code_template] `ts_decay_exp(signal, 20)`
- [code_template] `ts_mean(signal, 20)`
- [code_template] `ts_median(signal, 10)`
- [code_template] `ts_mean(close, 60)` not `ts_mean(close, 5)`
- [code_template] `ts_zscore(x, 100)` instead of `ts_zscore(x, 10)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
