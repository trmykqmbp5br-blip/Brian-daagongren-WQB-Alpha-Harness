---
title: "Neutralize-then-decay vs decay-then-neutralize: the order is NOT interchangeable — 0.3 Sharpe gap on the same signal (US"
type: forum_insight
permalink: memory/forum_insights/forum_42249132162583_neutralize-then-decay-vs-decay-t
item_id: 42249132162583
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# Neutralize-then-decay vs decay-then-neutralize: the order is NOT interchangeable — 0.3 Sharpe gap on the same signal (US

## Observations
- [summary] Most pipelines treat decay and neutralization as independent knobs: you pick decay=5, you pick industry neutralization, done. But these two operations do not commute, and the order silently changes what your alpha actually is.
Two orders, two different alphas:
A. group_neutralize(ts_decay_linear(x, 5), industry) — decay first
You smooth the raw signal over 5 days, then remove industry exposure as of TODAY. Problem: the decayed signal contains stale cross-sectional structure — industry weights from 3-4 days ago leak through, because today's neutralization can't remove yesterday's industry tilt embedded in the average. On a USA/TOP3000/D1 fundamental signal I measured residual industry exposure ~2.3x higher than order B.
B. ts_decay_linear(group_neutralize(x, industry), 5) — neutralize first
Each day's signal is industry-clean before averaging, so the decayed composite stays clean. Same signal, same parameters: Sharpe 1.41 vs 1.12 for order A, turnover nearly identical (11.8% vs 12.1%).
When does order A ever win? When your signal's industry exposure IS the alpha's timing component — e.g., sector-rotation style signals where you want the decay to blend recent industry tilts. That's rare, and if it's what you want, it should be explicit, not an accident of pipeline order.
Quick check for your own alphas: run both orders on one of your submitted expressions. If the Sharpe gap is > 0.15, your decay length is long enough that stale exposure matters, and you should standardize on neutralize-first.
Do you standardize the order in your templates, or decide case by case? And has anyone found a signal family where decay-first consistently wins? Curious whether sector-rotation is really the only exception.
- [code_template] `group_neutralize(ts_decay_linear(x, 5), industry)`
- [code_template] `ts_decay_linear(group_neutralize(x, industry), 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
