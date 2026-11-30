---
title: "THE QUANT RESEARCHER DIVERSITY PROBLEM"
type: forum_insight
permalink: memory/forum_insights/forum_42889040497559_the-quant-researcher-diversity-p
item_id: 42889040497559
votes: 0
tags: [forum, general]
---

# THE QUANT RESEARCHER DIVERSITY PROBLEM

## Observations
- [summary] Stop Building 100 Alphas That Say the Same Thing
One of the biggest lessons I’m learning in quantitative research is that having many alphas is not the same as having a diverse alpha library.
You can have 100 alphas and still have one idea repeated 100 times.
For example, imagine these signals:
rank(ts_rank(close,20))
rank(ts_zscore(close,60))
rank(ts_decay_linear(rank(close),20))
They look different.
But economically, they may all be exploiting a similar price-momentum effect.
So the real question is not:
“How many alphas have I created?”
It is:
“How many independent sources of information have I discovered?”
1. Diversify the economic idea
Instead of creating everything from price and volume, deliberately explore different economic mechanisms.
For example:
Momentum
ts_rank(close,60)
Earnings expectations
rank(anl69_cpss_best_eeps_nxt_yr)
Risk
rank(probability_second_bucket_five_day_label_zero_tech17_1)
Fundamentals
rank(fnd31_adpmoc)
These aren't merely different datasets.
They represent different economic stories.
That is where real diversity begins.
2. Diversify your data sources
A useful question before building an alpha is:
“What information is this alpha actually consuming?”
If your last 20 alphas all use price momentum, creating another 20 variations with different decay periods doesn't necessarily increase your information set.
Instead, tr
- [code_template] `rank(ts_rank(close,20))`
- [code_template] `rank(ts_zscore(close,60))`
- [code_template] `rank(ts_decay_linear(rank(close),20))`
- [code_template] `ts_rank(close,60)`
- [code_template] `rank(anl69_cpss_best_eeps_nxt_yr)`
- [code_template] `rank(probability_second_bucket_five_day_label_zero_tech17_1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
