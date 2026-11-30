---
title: "Examples of 101 Formulaic Alphas"
type: forum_insight
permalink: memory/forum_insights/forum_28461952505623_examples-of-101-formulaic-alphas
item_id: 28461952505623
votes: 0
tags: [forum, general]
---

# Examples of 101 Formulaic Alphas

## Observations
- [summary] The calculation formulas for the 101 factors extracted from the paper
101 Formulaic Alphas

Formulaic Expressions for Alphas

Alpha#1:
(rank(Ts_ArgMax(SignedPower(((returns < 0) ? stddev(returns, 20) : close), 2.), 5)) - 0.5)

Alpha#2:
(-1 * correlation(rank(delta(log(volume), 2)), rank(((close - open) / open)), 6))

Alpha#3:
(-1 * correlation(rank(open), rank(volume), 10))

Alpha#4:
(-1 * Ts_Rank(rank(low), 9))

Alpha#5:
(rank((open - (sum(vwap, 10) / 10))) * (-1 * abs(rank((close - vwap)))))

Alpha#6:
(-1 * correlation(open, volume, 10))

Alpha#7:
((adv20 < volume) ? ((-1 * ts_rank(abs(delta(close, 7)), 60)) * sign(delta(close, 7))) : (-1* 1))

Alpha#8:
(-1 * rank(((sum(open, 5) * sum(returns, 5)) - delay((sum(open, 5) * sum(returns, 5)), 10))))

Alpha#9:
((0 < ts_min(delta(close, 1), 5)) ? delta(close, 1) : ((ts_max(delta(close, 1), 5) < 0) ? delta(close, 1) : (-1 * delta(close, 1))))

Alpha#10:   rank(((0 < ts_min(delta(close, 1), 4)) ? delta(close, 1) : ((ts_max(delta(close, 1), 4) < 0) ? delta(close, 1) : (-1 * delta(close, 1)))))

Alpha#11:
((rank(ts_max((vwap - close), 3)) + rank(ts_min((vwap - close), 3))) * rank(delta(volume, 3)))

Alpha#12:
(sign(delta(volume, 1)) * (-1 * delta(close, 1)))

Alpha#13:
(-1 * rank(covariance(rank(close), rank(volume), 5)))

Alpha#14:
((-1 * rank(delta(returns, 3))) * correlation(open, volume, 10))

Alpha#1
- [code_template] `rank(Ts_ArgMax(SignedPower(((returns < 0) ? stddev(returns, 20) : close), 2.), 5)) - 0.5)`
- [code_template] `rank(delta(log(volume), 2)), rank(((close - open) / open)), 6))`
- [code_template] `rank(open), rank(volume), 10))`
- [code_template] `rank(low), 9))`
- [code_template] `rank((open - (sum(vwap, 10) / 10))) * (-1 * abs(rank((close - vwap)))))`
- [code_template] `ts_rank(abs(delta(close, 7)), 60)) * sign(delta(close, 7))) : (-1* 1))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
