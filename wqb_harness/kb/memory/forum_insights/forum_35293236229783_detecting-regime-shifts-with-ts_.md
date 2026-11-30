---
title: "Detecting Regime Shifts with ts_std and ts_corr"
type: forum_insight
permalink: memory/forum_insights/forum_35293236229783_detecting-regime-shifts-with-ts_
item_id: 35293236229783
votes: 0
tags: [forum, general]
---

# Detecting Regime Shifts with ts_std and ts_corr

## Observations
- [summary] High TS volatility often signals regime change.
Computing rolling
`ts_std(signal, N)`
or correlations between signals (
`ts_corr(alpha1, alpha2, N)`
) can reveal clustering risks.
I’ve used this to dynamically adjust decay lengths and exposure caps in OS testing.
- [code_template] `ts_std(signal, N)`
- [code_template] `ts_corr(alpha1, alpha2, N)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
