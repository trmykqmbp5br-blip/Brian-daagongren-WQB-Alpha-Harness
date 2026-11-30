---
title: "Understanding Usage of ts_vector_proj Operator in Research"
type: forum_insight
permalink: memory/forum_insights/forum_42099018018967_understanding-usage-of-ts_vector
item_id: 42099018018967
votes: 0
tags: [forum, general]
---

# Understanding Usage of ts_vector_proj Operator in Research

## Observations
- [summary] What the Operator Actually Does

Think of
`ts_vector_proj(x, y, d)`
as a tool that measures how much of one time-series moves in perfect lockstep with another over a specific window of time, and then extracts that matching behavior.

Imagine you are looking at the chart of a specific stock,
x
, and the chart of its broader industry index,
y
, over the last few days,
d

Instead of just checking if they generally go up or down together, the operator treats the entire recent price path of each asset as a distinct shape or path in space. It then calculates exactly how much of the path of
x
is just a scaled copy of the path of
y

The output tells you the exact value of that copied behavior right now.

Instead of looking at the data points individually, it treats the last
d
days of
x
and
y
as two complete, directional arrows (vectors) in space. It then projects the vector of
x
directly down onto the vector of
y

`Vector x (Last d days of asset x)`
- [code_template] `ts_vector_proj(x, y, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
