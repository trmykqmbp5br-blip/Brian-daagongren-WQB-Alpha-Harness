---
title: "[BRAIN TIPS] Why is linear combination of expressions in one alpha not recommended?"
type: forum_insight
permalink: memory/forum_insights/forum_15238236356375_-brain-tips-why-is-linear-combi
item_id: 15238236356375
votes: 0
tags: [forum, low_sharpe, concentrated_weight]
---

# [BRAIN TIPS] Why is linear combination of expressions in one alpha not recommended?

## Observations
- [summary] Linear combination of multiple alphas in one alpha expression may lead to better performance in stat wise (IS performance). However, it is discouraged to do so for 3 reasons:

If Linear combination is used just to combine inferior alphas to yield a submittable alpha, this is as good as
allocating one's capital to each inferior alpha according to its weight

If each expression within the alpha has different scale, it is likely the expression that generate smaller weight magnitude can have trivial impact on the entire signal.

For example, let’s look into the following alpha expression consisting of two sub-expressions:

-ts_delta(close,5)-rank(ts_delta(close,5))

Both sub-expressions are classic ways to implement the idea of reversion. However, the two sub-expressions have different weight magnitude. The first sub-expression's output is change in stock prices which would be much larger than the second sub-expressions output: rank values in range of [0,1]. So the second sub-expression may have a negligible contribution to the alpha.

3. When using linear combination, we cannot check the correlations of the sub-expressions. Therefore, even though it may have improved performance in the IS setting, it could be riskier in out-of-sample because of the possibility of them being highly correlated, leading to sharper drawdowns.

Try focusing on making your alpha as simple as possible.

Implementation of ori
- [code_template] `ts_delta(close,5)-rank(ts_delta(close,5))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
