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
The `max(Turnover, 0.125)` is a floor. Below 12.5% you get no extra Fitness credit, but above 12.5% Fitness drops as turnover grows. In practice most `Fitness FAIL / Sharpe PASS` alphas are just high-turnover alphas.

Good alphas have low turnover because low turnover = lower transaction costs.

### How to reduce turnover

You don't want to kill the signal, you want to smooth the _weights_. Use in this order:

*1. Decay / smoothing operators - your first lever*
This is the standard fix. Instead of raw signal, wrap it:
ts_decay_linear(signal, 10)
ts_decay_exp(signal, 20) // stronger smoothing
ts_mean(signal, 20)
ts_median(signal, 10)
This makes weights change slowly day-to-day. Community consensus: decay 5-20 days is sweet spot.

*2. Use slower inputs*
- Longer lookbacks: `ts_mean(close, 60)` not `ts_mean(close, 5)`
- Fundamental data `fnd6_`, `mdf_` updates quarterly -&gt; naturally 5-25% turnover vs 40-60% for price/volume
- `ts_zscore(x, 100)` instead of `ts_zscore(x, 10)`

*3. Rank and neutralize*
Cross-sectional operations stabilize:
group_rank(ts_mean(close,20), subindustry)
group_zscore(signal, sector)
Neutralization reduces systematic drift that causes churn.

*4. Trade only when needed - 3rd order alphas*
trade_when(volume &gt; ts_mean(volume,20), signal, 0)
trade_when(signal &gt; 0.8, signal, 0)
`trade_when(condition, signal, 0)` stops trading in noisy periods.

*5. Combine / average signals*
Single
- [code_template] `ts_decay_linear(signal, 10)`
- [code_template] `ts_decay_exp(signal, 20)`
- [code_template] `ts_mean(signal, 20)`
- [code_template] `ts_median(signal, 10)`
- [code_template] `ts_mean(close, 60)` not `ts_mean(close, 5)`
- [code_template] `ts_zscore(x, 100)` instead of `ts_zscore(x, 10)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
