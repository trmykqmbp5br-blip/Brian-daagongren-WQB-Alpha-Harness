---
title: "TECHNIQUES ONE CAN USE TO FIX IS LADDER"
type: forum_insight
permalink: memory/forum_insights/forum_43462553122711_techniques-one-can-use-to-fix-is
item_id: 43462553122711
votes: 0
tags: [forum, high_turnover]
---

# TECHNIQUES ONE CAN USE TO FIX IS LADDER

## Observations
- [summary] TECHNIQUES ONE CAN USE TO FIX IS LADDER
Is ladder generally means the alpha is not performing consistently enough across the required in-sample ladder periods. And here are the Tips tailored for all the consultants facing the issue as a warning or a fail.
1.
Self Boosting:
raw = ts_rank(signal,60)
Boosted = raw*1(1+raw)
group_neutralize(boosted,industry)
2.
Instead of relying heavily on a very short lookback,use a longer one.
eg; ts_rank(x,120)
instead of:
ts_rank(x,20)
3.
Apply the following operators and they will automatically fix the is ladder issues;
1.ts_decay_linear(x,d,dense = false)
2.hump(x,hump = 0.01)
3.group_zscore(signal,industry)
4.winsorize(x,std = 4)
N/B The operators named above will completely fix the is ladder  issue if used properly and applied  in a right way.

4.
Combine two independent signals.
If one factor is unstable, combine it with another signal that captures a different effect.
eg: rank(ts_rank(x,120)*rank(ts_rank(x,252)
if one signal performs poorly in one ladder, the other or the second signal can help to stabilize the overall alpha.

The above techniques can help one, alot if used properly.Thank you.
- [code_template] `ts_rank(signal,60)`
- [code_template] `group_neutralize(boosted,industry)`
- [code_template] `ts_rank(x,120)`
- [code_template] `ts_rank(x,20)`
- [code_template] `ts_decay_linear(x,d,dense = false)`
- [code_template] `hump(x,hump = 0.01)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
