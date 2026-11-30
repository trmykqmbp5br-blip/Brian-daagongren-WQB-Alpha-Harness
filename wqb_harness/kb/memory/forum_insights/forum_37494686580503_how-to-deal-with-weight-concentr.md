---
title: "how to deal with weight concentration."
type: forum_insight
permalink: memory/forum_insights/forum_37494686580503_how-to-deal-with-weight-concentr
item_id: 37494686580503
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# how to deal with weight concentration.

## Observations
- [summary] Weight concentration happens when a few extreme signals dominate portfolio weights.
`kth_element(x, d, k)`
handles this by selecting a
robust extreme
over lookback
d
, which both
caps weights
and
reduces turnover
by avoiding frequent jumps from outliers.
`ts_backfill(a, d)`
is an alternative that
reduces weight concentration
by carrying forward sparse signals
- [code_template] `ts_backfill(a, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
