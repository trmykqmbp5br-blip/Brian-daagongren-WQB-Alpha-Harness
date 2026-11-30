---
title: "Can I use Trade_when to decease the Turnover?"
type: forum_insight
permalink: memory/forum_insights/forum_27675353441431_can-i-use-trade_when-to-decease
item_id: 27675353441431
votes: 0
tags: [forum, high_turnover]
---

# Can I use Trade_when to decease the Turnover?

## Observations
- [summary] In my understanding, The Turnover is too high means the trading frequency is too high. So, I want to set some limitations for my alpha and don't allow it to trade at any time.

For example, my original alpha is:

`Hello World.`

And then, my new alpha is:

`triggerTradeExp = (rank(volume) > 0.5) AlphaExp= Hello World. triggerExitExp = (rank(volume) <= 0.5) trade_when(triggerTradeExp, AlphaExp, triggerExitExp)`

I thought this would reduce the trading frequency and reduce the Turnover, but it didn't. Sometimes, it even increased the turnover. I don't know what is the problem. Does anyone know this?
- [code_template] `rank(volume) > 0.5) AlphaExp= Hello World. triggerExitExp = (rank(volume) <= 0.5) trade_when(triggerTradeExp, AlphaExp, triggerExitExp)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
