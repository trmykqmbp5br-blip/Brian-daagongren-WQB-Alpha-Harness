---
title: "How to Understand inst_pnl(x)?"
type: forum_insight
permalink: memory/forum_insights/forum_35037876380183_how-to-understand-inst_pnl-x
item_id: 35037876380183
votes: 0
tags: [forum, general]
---

# How to Understand inst_pnl(x)?

## Observations
- [summary] I’m a bit confused about how to interpret inst_pnl(x). The docs say it generates PnL per instrument, but does that mean the actual profit/loss of each position, or is it more like just the price change from one day to the next?
For example, if I try something simple like alpha = rank(close), then inst_pnl(alpha) seems to give the daily PnL for instruments that are held, with 0 for the ones that aren’t. Am I thinking about this the right way, or is it defined differently?
- [code_template] `rank(close), then inst_pnl(alpha)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
