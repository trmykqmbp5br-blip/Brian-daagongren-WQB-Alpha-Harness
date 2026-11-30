---
title: "Event Alphas with trade_when"
type: forum_insight
permalink: memory/forum_insights/forum_35229962291607_event-alphas-with-trade_when
item_id: 35229962291607
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# Event Alphas with trade_when

## Observations
- [summary] I tried designing an event-driven alpha around earnings release windows. Using `trade_when(event_condition, alpha_expression, -1)` limited exposure to just before/after earnings. The results showed better Sharpe but very low turnover. This makes sense since the alpha is only active in short bursts.
👉 Any ideas to increase turnover for such event alphas, without destroying their logic? Or do you usually accept low-turnover as a trade-off for precision in event-based strategies?
- [code_template] `trade_when(event_condition, alpha_expression, -1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
