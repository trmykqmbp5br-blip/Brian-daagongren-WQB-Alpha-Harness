---
title: "Event Windows + Continuous Factors — A Winning Blend"
type: forum_insight
permalink: memory/forum_insights/forum_35374959742999_event-windows-continuous-facto
item_id: 35374959742999
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# Event Windows + Continuous Factors — A Winning Blend

## Observations
- [summary] Event-driven signals like earnings, dividends, or news shocks can deliver
huge but spiky Sharpe
. But on their own, they lack turnover and continuity. My solution was to combine them with continuous baselines:

Event alpha:
`trade_when(earnings_event, rank(revision), NaN)`

Continuous alpha:
`ts_rank(price/ts_sma(price,20),60)`

Final: weighted blend (0.6 × event + 0.4 × continuous)

This hybrid gave stable performance — sharp returns around events, plus smoother exposure in between.

👉 Question: Do you integrate event alphas into continuous portfolios, or let them stand alone?
- [code_template] `trade_when(earnings_event, rank(revision), NaN)`
- [code_template] `ts_rank(price/ts_sma(price,20),60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
