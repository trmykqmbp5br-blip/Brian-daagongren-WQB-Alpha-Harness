---
title: "THE FAT ONES AREN'T BETTER: I AUDITED MY 113 SUBMITTED ALPHAS"
type: forum_insight
permalink: memory/forum_insights/forum_43806031581591_the-fat-ones-aren-t-better-i-au
item_id: 43806031581591
votes: 0
tags: [forum, low_fitness, low_sharpe]
---

# THE FAT ONES AREN'T BETTER: I AUDITED MY 113 SUBMITTED ALPHAS

## Observations
- [summary] TL;DR
— I pulled all 113 of my submitted alphas and measured them against the operator/field standards veteran Masters keep repeating.

68% of my pool fails those standards.
But the interesting part is what I found when I split the pool in two.

The standards I was auditing against

I kept reading the same numbers from people who have actually made Master:

operators per alpha < 3.5
(and < 3 if you want a top-25 ranking)

fields per alpha < 1.2

So I measured my own pool. The result:

`avg operators per alpha = 7.65 (median 6)
avg fields per alpha = 2.83 (median 2)
68% of my alphas exceed those standards`

Not great. But then I sorted the pool by operator count and found something I didn't expect.

My pool has two peaks

It splits cleanly into two entirely different populations:

Group

Count

Operators

Fields

IS Sharpe

Where they came from

Heavy

40

13 – 33

4–6

2.5 – 3.93

early multi-statement composites (
`my_group = bucket(...); alpha = rank(group_rank(...))`
)

Thin

36

1 – 3

1

1.70 – 1.85

single-field, single-operator ideas

Here is what the thin ones actually look like:

`1 operator, 1 field IS Sharpe 1.83 Fitness 2.08
1 operator, 1 field IS Sharpe 1.84 Fitness 1.78
3 operators, 1 field IS Sharpe 1.85 Fitness 1.57
1 operator, 1 field IS Sharpe 1.70 Fitness 1.52
2 operators, 1 field IS Sharpe 1.85 Fitness 1.37`

The thin alphas
- [code_template] `bucket(...)`
- [code_template] `rank(group_rank(...))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
