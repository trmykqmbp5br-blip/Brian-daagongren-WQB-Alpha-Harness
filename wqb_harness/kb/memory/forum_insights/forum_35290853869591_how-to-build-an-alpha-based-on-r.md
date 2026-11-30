---
title: "How to build an alpha based on ROE condition?"
type: forum_insight
permalink: memory/forum_insights/forum_35290853869591_how-to-build-an-alpha-based-on-r
item_id: 35290853869591
votes: 0
tags: [forum, general]
---

# How to build an alpha based on ROE condition?

## Observations
- [summary] Hi all,

I want to long stocks when
ROE > 15%
and short when
ROE < 10%

I tried something like:

`if_else (ROE > 0.15 , rank(-returns), trade_when (ROE < 0.1 , - 1 , - 1 ))`

My idea:

If ROE > 0.15 → use
`rank(-returns)`
→ should long stocks with higher signal.

If ROE < 0.10 → output = -1 → short.

Does this logic make sense? Or is there a cleaner way to implement it?
- [code_template] `if_else (ROE > 0.15 , rank(-returns), trade_when (ROE < 0.1 , - 1 , - 1 ))`
- [code_template] `rank(-returns)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
