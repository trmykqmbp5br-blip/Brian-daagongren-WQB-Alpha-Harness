---
title: "Does using rank always mean having a long position?"
type: forum_insight
permalink: memory/forum_insights/forum_17623460265239_does-using-rank-always-mean-havi
item_id: 17623460265239
votes: 0
tags: [forum, general]
---

# Does using rank always mean having a long position?

## Observations
- [summary] As we know rank always returns a value between 0 and 1 , does it mean that using -rank(ts_delta(close,5)) mean that we would short the stocks whose difference is high with more than confidence and short the stocks with low difference with somewhat less confidence?
- [code_template] `rank(ts_delta(close,5))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
