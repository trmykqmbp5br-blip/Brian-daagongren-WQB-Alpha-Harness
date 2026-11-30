---
title: "Building Composite Alphas with Cross-Dataset Interactions"
type: forum_insight
permalink: memory/forum_insights/forum_35374984387223_building-composite-alphas-with-c
item_id: 35374984387223
votes: 0
tags: [forum, low_sharpe]
---

# Building Composite Alphas with Cross-Dataset Interactions

## Observations
- [summary] Instead of just blending alphas post-hoc, I’ve had success designing
cross-dataset interactions
within expressions:

`rank (anlystsn/adv20) * rank (ts_zscore(fundamental_PE, 60 ))`

This captures stocks with analyst support AND attractive valuations. In MAPC, such interactions often reduce Prod Corr while boosting Sharpe.

Downside: complexity increases risk of overfitting. My approach:

Keep formulas short (≤3 main operators).

Stress test across multiple universes.

Only retain signals robust to neutralization.

👉 Question: Do you prefer simple independent signals combined later, or richer interaction alphas upfront?
- [code_template] `rank (anlystsn/adv20) * rank (ts_zscore(fundamental_PE, 60 ))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
