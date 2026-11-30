---
title: "Why Some Alphas “Die Quietly” OS Instead of Crashing"
type: forum_insight
permalink: memory/forum_insights/forum_36862383456663_why-some-alphas-die-quietly-os
item_id: 36862383456663
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# Why Some Alphas “Die Quietly” OS Instead of Crashing

## Observations
- [summary] Not all bad OS alphas crash. Some just flatten slowly.

Pattern I’ve noticed:

Turnover stays fine

Correlation acceptable

Sharpe bleeds gradually over months

Post-mortem usually shows:

Excessive reliance on rank ordering

Little sensitivity to magnitude changes

Alpha becomes “too democratic” over time

What helped:

Re-introducing
controlled magnitude
via signed_power(<1)

Letting strong signals stay strong instead of compressing everything

This taught me that robustness doesn’t mean removing all extremes — it means
controlling them intelligently

Does anyone else track
how
an alpha decays OS — sharp vs silent?
- [code_template] `signed_power(<1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
