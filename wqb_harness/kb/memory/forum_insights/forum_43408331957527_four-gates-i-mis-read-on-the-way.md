---
title: "Four gates I mis-read on the way to a submission (with numbers)"
type: forum_insight
permalink: memory/forum_insights/forum_43408331957527_four-gates-i-mis-read-on-the-way
item_id: 43408331957527
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_margin]
---

# Four gates I mis-read on the way to a submission (with numbers)

## Observations
- [summary] Most of the time I lose in a research run is not spent finding signal — it is spent mis-reading the gates. Four things I got wrong recently, with the numbers that corrected me. Examples are EUR / TOP2500 / delay 1, neutralization SLOW_AND_FAST.
1. Fitness has a turnover floor
`fitness = sharpe × sqrt(|returns| / max(turnover, 0.125))`
The 0.125 floor matters more than it looks. One candidate of mine sat at Sharpe 1.61, turnover 0.065, fitness 0.74. Because turnover was below the floor, the denominator was pinned at 0.125 — so trading more raised returns without moving the denominator. Lowering decay from 10 to 2 moved turnover 0.065 → 0.080 and fitness 0.74 → 0.82.
Real, but bounded: about +0.08. Once turnover clears 0.125 the lever is gone, because the denominator starts tracking. Useful for closing a small gap; do not plan a rescue around it.
2. Wrapping a cross-sectional core in a time-series operator can delete the signal
Same field, same settings, single-leg versions:
`group_rank(field, sector)`
→ Sharpe 0.94, fitness 0.34, margin 6.11 bp, turnover 0.052
`ts_mean(rank(field), 12)`
→ Sharpe 0.23, fitness 0.05, margin 1.60 bp
`rank(ts_rank(group_rank(field, subindustry), 45))`
→ Sharpe 0.27, fitness 0.05, margin 0.71 bp
For a quarterly fundamental field, the cross-sectional comparison — cheap or expensive versus peers — is where the information lives. Wrapping it in a time-series average did not smooth noise; it diluted the signal. The collapsed margin is the tell: an outer
`rank()`
compresses the output distribution, and margin falls with it.
If you want time-series behaviour, apply it inside the core — for example
`group_rank(ts_delta(field, 66), sector)`
— rather than around it. In my runs that hybrid was by far the strongest single-leg form, and it is also what made the two-year gate crossable later on.
3. ts_delta on a s
- [code_template] `group_rank(field, sector)`
- [code_template] `ts_mean(rank(field), 12)`
- [code_template] `rank(ts_rank(group_rank(field, subindustry), 45))`
- [code_template] `group_rank(ts_delta(field, 66), sector)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
