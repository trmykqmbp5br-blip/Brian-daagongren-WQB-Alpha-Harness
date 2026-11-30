---
title: "Can you use multiple trade_when operators?"
type: forum_insight
permalink: memory/forum_insights/forum_23832489212055_can-you-use-multiple-trade_when
item_id: 23832489212055
votes: 0
tags: [forum, general]
---

# Can you use multiple trade_when operators?

## Observations
- [summary] Just a simple example I won't actually use. Let's say I decide to go long when volume is above average:

trade_when(volume>adv20, 1, -1)

And go short where the close is lower than the open:

trade_when(close<open, -1, -1)

It doesn't seem to me the second expression has any effect. How do I do this?
- [code_template] `trade_when(volume>adv20, 1, -1)`
- [code_template] `trade_when(close<open, -1, -1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
