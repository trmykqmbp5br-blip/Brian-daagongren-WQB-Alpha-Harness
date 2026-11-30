---
title: "IMPROVING FITNESS"
type: forum_insight
permalink: memory/forum_insights/forum_37573320888215_improving-fitness
item_id: 37573320888215
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# IMPROVING FITNESS

## Observations
- [summary] The key to pushing fitness higher comes down to this: fitness is essentially Sharpe × √(|returns| / max(turnover, 0.125)), so ruthlessly slashing turnover is the single biggest lever.Anything consistently above 70% gets hammered by the 0.125 floor and the square root in the denominator, while also inflating volatility and drawdowns to hurt Sharpe. Start by layering decay_linear right on your core signal (e.g., decay_linear(rank(ts_delta(close, 5)), 5)) to smooth daily jumps and often cut turnover TO BELOW 70% while preserving most of the edge . To boost Sharpe without sacrificing returns, neutralize aggressively .Rank everything cross-sectionally to tame outliers and improve consistency, and multiply with  operators  like ts_rank to sidestep illiquid names that spike drawdowns. If returns are still too low even with solid Sharpe, shift to more liquid universes (TOP1000–3000 US), add momentum filters for bigger moves, or layer orthogonal ideas (e.g.,news buzz like ts_av_diff(buzzvec, 20)) but decay and neutralize them hard to avoid correlation problem.
- [code_template] `rank(ts_delta(close, 5)), 5))`
- [code_template] `ts_av_diff(buzzvec, 20))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
