---
title: "Deep Dive: Sequencing Time-Series (ts_rank, ts_scale) and Cross-Sectional (rank, group_rank) Transformations"
type: forum_insight
permalink: memory/forum_insights/forum_42801563919895_deep-dive-sequencing-time-serie
item_id: 42801563919895
votes: 0
tags: [forum, concentrated_weight]
---

# Deep Dive: Sequencing Time-Series (ts_rank, ts_scale) and Cross-Sectional (rank, group_rank) Transformations

## Observations
- [summary] Hello Fellow Quants,

A fundamental decision when engineering composite alpha signals is the operational sequence used to normalize raw factor inputs. Specifically, whether to apply time-series transformations before cross-sectional operations, or vice versa, profoundly impacts the final signal distribution and portfolio risk parameters.

Scenario A: Time-Series First, Cross-Sectional Second

Applying
`ts_rank(x, 120)`
or
`ts_scale(x, 120)`
first normalizes each asset’s current factor value against its own rolling historical baseline (e.g., 6 months of historical observations). This step effectively strips out individual asset baseline bias, isolating periods where a stock's current metric is historically anomalous. Following this with a cross-sectional
`rank()`
or
`group_rank(..., industry)`
standardizes these relative historical shifts across the entire active investment universe on a given day. This creates a uniform weight distribution while preserving asset-level historical context.

Scenario B: Cross-Sectional First, Time-Series Second

Conversely, applying cross-sectional ranking first converts the raw factor into a daily percentile rank across all universe assets. If you then apply a time-series operator like
`ts_rank(rank(x), 120)`
on those daily cross-sectional ranks, you measure whether an asset’s relative standing in the universe is improving or deteriorating rela
- [code_template] `ts_rank(x, 120)`
- [code_template] `ts_scale(x, 120)`
- [code_template] `group_rank(..., industry)`
- [code_template] `ts_rank(rank(x), 120)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
