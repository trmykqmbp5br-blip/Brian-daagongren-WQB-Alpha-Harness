---
title: "[BRAIN TIPS] How are stop loss and take profit determined?"
type: forum_insight
permalink: memory/forum_insights/forum_15238260014231_-brain-tips-how-are-stop-loss-a
item_id: 15238260014231
votes: 0
tags: [forum, general]
---

# [BRAIN TIPS] How are stop loss and take profit determined?

## Observations
- [summary] From a technical standpoint, let’s say you are simulating an event alpha (and every stop-loss alpha is at least an exit-event alpha). The simplest way to exit a stock position when its profit or loss is over 10 percent is shown below:

close_at_event = trade_when(event, close, -1);

alpha = trade_when(event, signal, abs(close - close_at_event) / close > .1);

alpha

From an idea perspective, it is wise to make the stop-loss limit smaller than the take-profit barrier. It is also recommended to do things like if a stock has gone down by 10 percent, wait and see if it goes down further. If tomorrow it is down by 2 percent more, then sell it, but if it is on the same level don’t exit the position.
- [code_template] `trade_when(event, close, -1)`
- [code_template] `trade_when(event, signal, abs(close - close_at_event) / close > .1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
