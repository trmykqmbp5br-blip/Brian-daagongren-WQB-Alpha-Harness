---
title: "[Alpha Machine] How do you optimize parameters within Alpha template?"
type: forum_insight
permalink: memory/forum_insights/forum_27266129583255_-alpha-machine-how-do-you-optim
item_id: 27266129583255
votes: 0
tags: [forum, low_fitness]
---

# [Alpha Machine] How do you optimize parameters within Alpha template?

## Observations
- [summary] Hello everyone, 👋
In the earlier discussions, we shared the idea of the
Alpha template
. The Alpha template aims to encapsulate a specific economic intuition. For example, consider the template from an
earlier post
:

group_zscore(subtract(group_zscore(<act_data>, industry), group_zscore(<est_data>, industry)), industry)

This template calculates the difference in group-normalized actual data versus estimated data. You can explore pairs of actual and estimated data in datasets such as analyst7. This template can be further extended to:

<group_compare_op_1>(<diff_op>(<group_compare_op_2>(<act_data>, <group_2>), <group_compare_op_3>(<est_data>, <group_3>)), <group_1>)

In this extended template, all the operators and group data turns into abstract choices. Each of these choices embodies the economic intuition behind the original selection. For instance, <group_compare_op_1> initially uses group_zscore, but other valid choices could include group_rank, which also compares the instrument to its relative peers in <group_1>.
Now, the question arises: how do you optimally choose for each available slot?  Below is an outline of a hill-climbing algorithm to identify favorable pairs:

Initialization: Start with an initial choice of parameters.

Evaluation: Simulate the expression and get the fitness.

Selection: Identify neighboring combinations by randomly choosing a different para
- [code_template] `group_zscore(subtract(group_zscore(<act_data>, industry), group_zscore(<est_data>, industry)), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
