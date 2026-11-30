---
title: "How do I use uncommon operators efficiently?"
type: forum_insight
permalink: memory/forum_insights/forum_39512513650583_how-do-i-use-uncommon-operators
item_id: 39512513650583
votes: 0
tags: [forum, high_turnover, self_correlation]
---

# How do I use uncommon operators efficiently?

## Observations
- [summary] These are the operators I want to understand:
kth_element(x, d, k, ignore=“NaN”)
ts_poly_regression(y, x, d, k = 1)
ts_target_tvr_decay(x, lambda_min=0, lambda_max=1, target_tvr=0.1)
ts_target_tvr_hump(x, lambda_min=0, lambda_max=1, target_tvr=0.1)
rank_gmean_amean_diff(input1, input2, input3,...)
regression_proj(y, x)
vector_neut(x, y)
vector_proj(x, y)

If anyone can help me explain them in simple terms and how to use them, I am very grateful. I especially need bunch of help in regression_proj, vector_neut and vector_proj as I keep creating alphas with unit warnings when using these operators.
- [code_template] `ts_poly_regression(y, x, d, k = 1)`
- [code_template] `ts_target_tvr_decay(x, lambda_min=0, lambda_max=1, target_tvr=0.1)`
- [code_template] `ts_target_tvr_hump(x, lambda_min=0, lambda_max=1, target_tvr=0.1)`
- [code_template] `regression_proj(y, x)`
- [code_template] `vector_neut(x, y)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
