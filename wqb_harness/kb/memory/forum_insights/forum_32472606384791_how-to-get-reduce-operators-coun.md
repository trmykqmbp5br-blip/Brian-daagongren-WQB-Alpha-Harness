---
title: "How to get reduce operators counted as as to increases operator count in Genius Section?"
type: forum_insight
permalink: memory/forum_insights/forum_32472606384791_how-to-get-reduce-operators-coun
item_id: 32472606384791
votes: 0
tags: [forum, general]
---

# How to get reduce operators counted as as to increases operator count in Genius Section?

## Observations
- [summary] Reduce operators work only in combo expression of super alphas but as per new rules in Q2 2025, superalphas don't affect operator count,so how will we use reduce operators to increase operator count.

I wrote the below alpha in ASI region in MINVOL1M universe with Statistical Neutralization

stats = generate_stats(alpha); innerCorr = self_corr(stats.hold_pnl,680); ic = if_else(innerCorr == 1.0, nan, innerCorr); maxCorr = reduce_max(ic);

(0.5*combo_a(alpha,nlength=1950,mode='algo3')+0.4*(1 - maxCorr))

and submitted it my but operator count due to use of reduce_max operator didnt increase.

Can some one please guide
- [code_template] `if_else(innerCorr == 1.0, nan, innerCorr)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
