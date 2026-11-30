---
title: "Two legs are not the same as one leg twice: notes on fixing a two-year gate"
type: forum_insight
permalink: memory/forum_insights/forum_43435827093015_two-legs-are-not-the-same-as-one
item_id: 43435827093015
votes: 0
tags: [forum, low_sharpe]
---

# Two legs are not the same as one leg twice: notes on fixing a two-year gate

## Observations
- [summary] I spent a long time treating the two-year sub-period Sharpe as a parameter problem — different windows, different decay, different neutralization. It was not. It was a geometry problem, and the fix was cheaper than anything I tried on the parameter axis. Examples below are EUR / TOP2500 / delay 1, neutralization SLOW_AND_FAST; all numbers are my own backtests.

1. "Level x change" on the same field beat any window I scanned

For a quarterly fundamental field X, my best two-leg skeleton pairs a cross-sectional
level
read with a
change
read of the same field:

`min( group_rank(X, sector), rank( ts_delta(X, 66) ) )`

Full-period Sharpe alone did not distinguish much. The sub-period (two-year) Sharpe did: the single-transform version of this field sat around 1.11, and adding the orthogonal second read lifted it to 1.76 — while sweeping the window across six values on the single-transform version moved the same number by less than 0.1 in total. Same two-leg skeleton, only the second leg's transform changed. If a yearly split is what is failing, look at what the legs read before you look at how long they read it.

The intuition I now use: the level leg answers
which
name (cross-sectional conviction), the change leg answers
when
(timing). Those are close to orthogonal, so the pair survives a yearly split; two legs answering the same question do not, because they agree on ranking and therefore contribute nothing to the split.

2. A geometry check that no backtest will run for you

Related trap that cost me a near-miss: I had a construction whose two legs were both
`group_rank`
of the same
`ts_delta`
of the same field —
`min(a, a)`
, a no-op with extra steps. It backtested fine. Nothing in the output flags it; reading the expression does.

I now put the two legs side by side and ask which one carries
when
and which carries
which
. If both answ
- [code_template] `group_rank(X, sector), rank( ts_delta(X, 66) ) )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
