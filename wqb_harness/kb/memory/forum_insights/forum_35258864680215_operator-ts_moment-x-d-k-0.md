---
title: "Operator: ts_moment(x, d, k=0)"
type: forum_insight
permalink: memory/forum_insights/forum_35258864680215_operator-ts_moment-x-d-k-0
item_id: 35258864680215
votes: 0
tags: [forum, general]
---

# Operator: ts_moment(x, d, k=0)

## Observations
- [summary] Definition

Computes the
k-th central moment
of
`x`
over the past
`d`
days.

Mathematically:

where xbar is the mean of
`x`
in the window.

Intuition

Central moments
describe the shape of a distribution around its mean.

Different values of
`k`
capture different statistical features:

k

Meaning

Notes

0

Always 1

By definition

1

Alwa
- [code_template] `ts_moment(x, d, k=0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
