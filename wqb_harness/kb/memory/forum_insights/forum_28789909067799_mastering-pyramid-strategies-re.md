---
title: "Mastering Pyramid Strategies: Regional Optimization Guide 🌍📊"
type: forum_insight
permalink: memory/forum_insights/forum_28789909067799_mastering-pyramid-strategies-re
item_id: 28789909067799
votes: 0
tags: [forum, general]
---

# Mastering Pyramid Strategies: Regional Optimization Guide 🌍📊

## Observations
- [summary] Mastering Pyramid Strategies: Regional Optimization Guide
🌍📊

Pyramid is a crucial metric on the WorldQuant platform, reflecting consultant performance and expertise. A well-planned regional strategy is essential for efficient Pyramid accumulation and leaderboard advancement. Here’s a refined, step-by-step guide tailored for GLB, ASI, TWN, and KOR regions to help you excel. 🚀

Phase 1: Building a Strong Base in ASI and TWN
🧱

Why Start Here?
ASI and TWN regions are beginner-friendly, featuring high-quality datasets with less competition. These regions are ideal for quickly generating Alphas.

Key Datasets:

ASI:

`mdl109`
,
`anl14`

TWN:

`oth423`
,
`mdl25`
,
`fundamental94`

Effective Templates:
Begin with simple, high-impact expressions such as:

`ts_rank(x, d) - ts_mean(x, d)
group_neutralize(ts_zscore(x, d), industry)`

These allow rapid validation and effective signal generation.

Goal:
Focus on producing 30–50 Alphas per region to establish a solid Pyramid foundation.

Phase 2: Expanding to GLB and KOR
🌍

GLB Region (Global):

Challenges:
Higher datafield overlap increases correlation risks.

Recommended Datasets:

`mdl77`
,
`risk62`
,
`anl69`

Strategies:
Repurpose ASI/TWN templates with minor adjustments, such as including
`group_cartesian_product`
for global signal granularity:

`group_zscore(ts_zscore(x, d), region)`

KOR Region (Korea):

Challenges:
Smaller
- [code_template] `ts_rank(x, d) - ts_mean(x, d)`
- [code_template] `group_neutralize(ts_zscore(x, d), industry)`
- [code_template] `group_zscore(ts_zscore(x, d), region)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
