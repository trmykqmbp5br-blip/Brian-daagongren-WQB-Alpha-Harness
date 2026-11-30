---
title: "What is Cluster alpha ?"
type: forum_insight
permalink: memory/forum_insights/forum_43656624262807_what-is-cluster-alpha
item_id: 43656624262807
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, concentrated_weight]
---

# What is Cluster alpha ?

## Observations
- [summary] What is a Cluster Alpha?

Instead of picking winning and losing individual stocks, a
Cluster Alpha
evaluates how well your formula predicts
entire industry trends
. On WorldQuant BRAIN, your positions are aggregated by industry cluster into a single net bet per group. If this macro-level portfolio generates consistent returns with a high Sharpe ratio, it earns the Cluster Alpha designation.

Sharpe Benchmarks:

$\ge 1.58$
for standard/US regions;
$\ge 1.0$
for select markets (such as IND, DEU, GBR, JPS, KOR, HKG, TWN).

Key Takeaway:
It is a performance badge that highlights structural market breadth. It runs alongside all standard submission checks (Turnover, Sub-universe, Fitness) without replacing them.

Core Syntax & Construction Logic

To construct an effective cluster-level signal, you must aggregate individual asset metrics across their respective industries before ranking them across the entire market.

Macro Aggregation:

`group_mean(expression, weight, industry)`
computes the weighted average metric for each sector or industry group and broadcasts it to all group members.

Cross-Group Scoring:
- [code_template] `group_mean(expression, weight, industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
