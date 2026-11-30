---
title: "ROBUST DATASETS FOR LIQUID UNIVERSE"
type: forum_insight
permalink: memory/forum_insights/forum_43665640199063_robust-datasets-for-liquid-unive
item_id: 43665640199063
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe]
---

# ROBUST DATASETS FOR LIQUID UNIVERSE

## Observations
- [summary] Hello everyone,

I have run some simple templates using only a single datafield across all datafields in
GLB/MINVOL1M
and compiled the statistics below to help you select datasets for Alpha research more effectively and efficiently
for the Liquid universe research

A few notes:

We simulate on the biggest universe instead of each liquid universe in each region to avoid bias and improve robustness

The templates only use
country neutralization
or
industry neutralization
(country exposure, with units already handled within the expression to allow comparison of stocks within the same industry across different countries).

The templates use exactly
1 datafield
and a few basic operators.

Since the templates only use 1 datafield, datasets that require 2 datafields to form a signal (e.g.,
option8, option4...
) will not show high performance in the statistics table.

Simulation period: 2014–2023.
The statistics below are based on 9 years only. You can simulate and check the
2023–2024
period as
SemiOS
to further enhance the robustness of your Alpha.

Dataset model77
is not included in the statistics as it is currently experiencing issues. You should also avoid submitting Alphas that use this dataset.

The templates have preprocessed data using
ts_backfill(x, 20)

How to use the information from the statistics table:

The table includes the following columns:
"field_count", "coverage>=4000", "Sharpe>=0.8", "sub-universeSharpe>=0.8", "constraintSharpe>=0.8", "riskNeutralizedSharpe>=0.8", "amerSharpe>=0.5", "apacSharpe&
- [code_template] `ts_backfill(x, 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
