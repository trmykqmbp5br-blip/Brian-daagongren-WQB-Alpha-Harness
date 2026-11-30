---
title: "How to record entry price and exit trade"
type: forum_insight
permalink: memory/forum_insights/forum_27360764713111_how-to-record-entry-price-and-ex
item_id: 27360764713111
votes: 0
tags: [forum, general]
---

# How to record entry price and exit trade

## Observations
- [summary] I have read the post in forums about how to set profit/ stop loss and they provide expressions as below:
close_at_event = trade_when(event, close, -1);
alpha = trade_when(event, signal, abs(close - close_at_event) / close > .1);
alpha
However, I don't understand how close_at_event can be entry price, and how do they exit the trade in this code
- [code_template] `trade_when(event, close, -1)`
- [code_template] `trade_when(event, signal, abs(close - close_at_event) / close > .1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
