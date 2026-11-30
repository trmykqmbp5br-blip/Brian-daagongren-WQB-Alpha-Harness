---
title: "HOW TO IMPROVE TURNOVER"
type: forum_insight
permalink: memory/forum_insights/forum_39210903844375_how-to-improve-turnover
item_id: 39210903844375
votes: 0
tags: [forum, high_turnover, low_fitness, concentrated_weight]
---

# HOW TO IMPROVE TURNOVER

## Observations
- [summary] To improve (or technically, reduce) turnover, you need to stabilize your alpha signal, so it doesn't trigger excessive buying and selling. High turnover increases trading costs, which hurts your alpha's Fitness score.

Here are the three most effective ways to reduce turnover, based on successful strategies from the platform.

1. 🎛️ Increase the Decay Parameter

The decay setting linearly reduces the weight of older data, smoothing out your signal. A higher decay value forces the alpha to consider a longer history, making it react less to short-term noise and resulting in much lower turnover.

· Example: A simple price reversion alpha, rank (SMA_30 - close), can have its turnover reduced from a high level to a more manageable one simply by increasing decay from 4 to 15 .

As a guideline, you can apply more aggressive decay adjustments based on your current turnover levels :

Turnover Range Recommended Decay Adjustment
0.7 (Very High) Multiply decay by 4
0.6 (High) Multiply decay by 3 and add 3
0.5 (High) Multiply decay by 3
0.3 - 0.4 (Moderate) Add 2 to decay

2. ⏳ Add a trade_when Condition

Instead of trading every day, use the trade_when function to only enter or exit positions when a specific condition is met . This is one of the most direct ways to reduce the number of trades.

· Basic Example: Only trade when today's volume is greater than the 20-day average volume. This filters out low-activity, potentially noisy days.
```
event = volume > adv20;
trade_when(event, your_alpha_expression, -1)
```
· Advanced Example: You can use more complex events, like only trading when the 5-day correlation between close price and volume is negative.
```
trade_when(ts_corr(close, volume, 5) < 0, your_alpha_expression, -1)
```

3. 📊 Apply a Neutralization

Neutralization (e.g., group_neutralize) adjusts your alpha weigh
- [code_template] `rank (SMA_30 - close)`
- [code_template] `trade_when(event, your_alpha_expression, -1)`
- [code_template] `trade_when(ts_corr(close, volume, 5) < 0, your_alpha_expression, -1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
