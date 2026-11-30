---
title: "reverse result of alpha use vector operator"
type: forum_insight
permalink: memory/forum_insights/forum_9975046148631_reverse-result-of-alpha-use-vect
item_id: 9975046148631
votes: 0
tags: [forum, low_fitness, low_sharpe]
---

# reverse result of alpha use vector operator

## Observations
- [summary] I am trying this alpha with setting USA /D1/Top3000:
vec_sum(scl12_alltype_buzzvec)

result of this alpha is Sharpe -2,12 Fitness: -0,9 Return -18,29

I just want reverse result to Sharpe 2,12 Fitness: 0,9 Return 18,29

so I try multi -1 to alpha with same setting :
-1* vec_sum(scl12_alltype_buzzvec)

result : Sharpe 1,6 Fitness: 0,6 Return 14,81

I don't know why it not reverse , and how i can get reverse result of first alpha.
- [code_template] `vec_sum(scl12_alltype_buzzvec)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
