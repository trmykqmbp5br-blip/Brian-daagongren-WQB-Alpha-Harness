---
title: "Trade_when vs Daily rebalancing"
type: forum_insight
permalink: memory/forum_insights/forum_39374110020503_trade_when-vs-daily-rebalancing
item_id: 39374110020503
votes: 0
tags: [forum, low_sharpe]
---

# Trade_when vs Daily rebalancing

## Observations
- [summary] When does trade_when actually outperform a standard daily alpha? I've been using
`trade_when(volume > adv20, positive_days, -1)`
for a momentum strategy and the Sharpe improves, but I'm not sure if that's because of the entry condition or just because I'm holding longer. How do you think about when to use trade_when vs. just adjusting decay
- [code_template] `trade_when(volume > adv20, positive_days, -1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
