---
title: "SuperAlpha > Combo Expression helps reduce correlation while still keeping performance"
type: forum_insight
permalink: memory/forum_insights/forum_34624397023639_superalpha-combo-expression-he
item_id: 34624397023639
votes: 0
tags: [forum, concentrated_weight]
---

# SuperAlpha > Combo Expression helps reduce correlation while still keeping performance

## Observations
- [summary] Previously, I usually just used "1" to distribute all the Alphas equally with the same weight. This CE often produced fairly good performance for SA, but the correlation was usually high.
To reduce correlation while still keeping a good amount of performance, I then used this CE:

`stats = generate_stats(alpha); innerCorr = self_corr(stats.returns, 500); ic = if_else(innerCorr == 1.0, nan, innerCorr); maxCorr = reduce_max(ic); 1 - maxCorr`

Recently, Brain also provided 3 additional CEs to help improve Combos:

`combo_a(alpha, nlength, mode)`

This Combo also retains part of the performance, but the correlation is still not very good.

In the offline sessions, I saw that some people had the idea of using ts_ir. I tried it, but the results were not good.

Do you have any Combo Expressions that help reduce correlation while still keeping performance?
- [code_template] `if_else(innerCorr == 1.0, nan, innerCorr)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
