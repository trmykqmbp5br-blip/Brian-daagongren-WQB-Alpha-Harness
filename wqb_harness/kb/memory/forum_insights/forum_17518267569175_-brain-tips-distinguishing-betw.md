---
title: "[BRAIN TIPS] Distinguishing Between rank(-A) and -rank(A)"
type: forum_insight
permalink: memory/forum_insights/forum_17518267569175_-brain-tips-distinguishing-betw
item_id: 17518267569175
votes: 0
tags: [forum, concentrated_weight]
---

# [BRAIN TIPS] Distinguishing Between rank(-A) and -rank(A)

## Observations
- [summary] Although simulating
rank(-A)
and
-rank(A)
yield identical performance metrics, they don't behave the same way in all scenarios.

Background Process

When these expressions are simulated, rank(-returns) would result in Alpha values in the range of [0, 1], while -rank(returns) would result in Alpha values in the range of [-1, 0], as seen in the green boxes below.

This difference in ranges between the two expressions would be neutralized away during the
background process
, when we subtract the average of the Alpha values from each Alpha value in the group, as shown in the red boxes below. Thereafter, the resultant weights for capital allocation would be the same for both expressions.

Although these two Alphas would produce the same results when simulated on their own, the same cannot be said when they are used with other expressions or operations.

Interactions with other Expressions

For example, when these two Alphas are each multiplied with another Alpha expression, the resultant Alpha values would differ in ranges and intervals, as seen in the red boxes below. Consequently, the neutralized values and ultimately the weights allocated would also differ.

Interactions with other Operators

The two expressions can also interact differently with operators. To illustrate this, we have Alpha 1 and 2 below using the if_else() operator.

Expression 1:

returns > 0? rank(-returns) : 1

Expression 2:

returns > 0? -rank(returns) : 1

Given the if-else condi
- [code_template] `rank(-A) and -rank(A)`
- [code_template] `rank(-A)`
- [code_template] `rank(-returns) would result in Alpha values in the range of [0, 1], while -rank(returns)`
- [code_template] `rank(-returns)`
- [code_template] `rank(returns)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
