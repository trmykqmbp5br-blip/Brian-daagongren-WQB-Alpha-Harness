---
title: "How to use the oprator of “Bucket”？"
type: forum_insight
permalink: memory/forum_insights/forum_33223026455831_how-to-use-the-oprator-of-bucke
item_id: 33223026455831
votes: 0
tags: [forum, general]
---

# How to use the oprator of “Bucket”？

## Observations
- [summary] DEF：bucket(rank(x), range="0, 1, 0.1" or buckets = "2,5,6,7,10")
1.
`rank(x)`
Function

Purpose
: Performs cross-sectional ranking on the variable
`x`
, returning the rank of each stock at a given time point (normalized to
`[0,1]`
or
`[1,N]`
).

Example
:

`rank ( close ) # Ranks stocks based on closing price`

By default,
`rank()`
returns a percentile rank in the range
`[0,1]`
(where 0 is the minimum and 1 is the maximum).

2.
`bucket(rank(x), range="...")`
Function

Purpose
: Divides the result of
`rank(x)`
into
quantile buckets
for group analysis (e.g., deciles, quintiles).

Parameters
:

`range="0,1,0.1"`
→ Divides the range from 0 to 1 into steps of 0.1 (i.e., 10 equal buckets).

`buckets="2,5,6,7,10"`
→ Custom bucket boundaries (e.g., 2%, 5%, 6%, 7%, 10% percentiles).

<
- [code_template] `bucket(rank(x), range="0, 1, 0.1" or buckets = "2,5,6,7,10")`
- [code_template] `rank ( close )`
- [code_template] `bucket(rank(x), range="...")`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
