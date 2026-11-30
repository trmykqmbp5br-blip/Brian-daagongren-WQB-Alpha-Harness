---
title: "Help in understading operator count per alpha"
type: forum_insight
permalink: memory/forum_insights/forum_32634960619671_help-in-understading-operator-co
item_id: 32634960619671
votes: 0
tags: [forum, general]
---

# Help in understading operator count per alpha

## Observations
- [summary] Can someone help me to understand how many operator will be counted in below expression.

A = datafield1 ;

rank(A)+rank(ts_delay(A,250))

total operators = 3 (rank, rank, ts_delay) or 2 ( rank, ts_delay)
- [code_template] `rank(A)+rank(ts_delay(A,250))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
