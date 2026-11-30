---
title: "Overfitting Risks in Power() Operator"
type: forum_insight
permalink: memory/forum_insights/forum_35374983896215_overfitting-risks-in-power-ope
item_id: 35374983896215
votes: 0
tags: [forum, general]
---

# Overfitting Risks in Power() Operator

## Observations
- [summary] The
`power(x,y)`
operator can be tempting, especially with y>1 to emphasize outliers. Example:

`power (ts_delta(price, 5 ), 2 )`

This magnified strong price moves, but often overfitted to rare spikes. Out-of-sample, performance collapsed.

Safer trick:

`signed_power (signal, 0.5 )`

compresses noise while keeping directionality.

Lesson:
Power amplifies risk
. Use it sparingly, and mostly with y<1 for robustness.

👉 Question: Have you found practical OS success with y>1 power transforms, or is it mostly curve-fitting?
- [code_template] `ts_delta(price, 5 ), 2 )`
- [code_template] `signed_power (signal, 0.5 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
