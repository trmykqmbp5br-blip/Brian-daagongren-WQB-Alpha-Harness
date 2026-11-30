---
title: "WorldQuant Brain (WQB) bucket Operator Guide"
type: forum_insight
permalink: memory/forum_insights/forum_32628642754711_worldquant-brain-wqb-bucket-op
item_id: 32628642754711
votes: 0
tags: [forum, general]
---

# WorldQuant Brain (WQB) bucket Operator Guide

## Observations
- [summary] The
`bucket`
operator in
WorldQuant Brain (WQB)
is used for binning numerical data, similar to
`pd.cut`
or
`pd.qcut`
in Python. It maps values into specified bins and returns the corresponding bin labels.

Two Main Ways to Use
`bucket`

1. Uniform Binning (
`range`
parameter)

Syntax:

`bucket ( rank ( x ) , range = "min, max, step" )`

`min`
: Starting value (lower bound).

`max`
: Ending value (upper bound).

`step`
: Bin width (interval size).

Example:
- [code_template] `bucket ( rank ( x ) , range = "min, max, step" )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
