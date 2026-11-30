---
title: "Counting Operators and Fields per Alpha in WorldQuant Brain"
type: forum_insight
permalink: memory/forum_insights/forum_34248663676695_counting-operators-and-fields-pe
item_id: 34248663676695
votes: 0
tags: [forum, general]
---

# Counting Operators and Fields per Alpha in WorldQuant Brain

## Observations
- [summary] Are the arithmetic symbols
+  -  /  ^  =
counted in operators per alpha? And what about
reverse, power, add, subtract
etc are included in operator count, and what are the differences?

And are  categorical inputs like
subindustry, industry, sector,  market, and exchange
counted in fields per alpha?

Example 1:

rank(df)^3 + group_rank(df, subindustry)

Example 2:

power(rank(df), 3) + group_rank(df, subsubindustry

In both examples, how many operators per alpha and fields per alpha are there?
- [code_template] `rank(df)^3 + group_rank(df, subindustry)`
- [code_template] `rank(df), 3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
