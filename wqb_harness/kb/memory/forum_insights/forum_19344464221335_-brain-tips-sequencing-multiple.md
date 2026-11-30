---
title: "[BRAIN TIPS] Sequencing Multiple Operators in an Expression"
type: forum_insight
permalink: memory/forum_insights/forum_19344464221335_-brain-tips-sequencing-multiple
item_id: 19344464221335
votes: 0
tags: [forum, low_sharpe, concentrated_weight]
---

# [BRAIN TIPS] Sequencing Multiple Operators in an Expression

## Observations
- [summary] Sequencing many operators in a logical sense can potentially reduce correlation or enhance the performance of an Alpha. The rationale behind this is that applying transformational operators changes the weights assigned to each stock, which can, in turn, alter the profit and loss (PnL). As a result, the correlation may decrease, potentially improving the performance of the Alpha.

For examples, consider the below Alpha:

Now applying “quantile()” outside of the Alpha and you can see the Sharpe ratio increases significantly.

Here are some best practices for this approach:

Preserve the simplicity of outer operators to keep the original idea. For instance, “rank(ts_rank(data field))” is preferable to “ts_rank(rank(data field))”. For more ideas on using operators, refer to:
Improve your Alphas with Signal Smoothing

Avoid using too many operators just to boost performance, as this can lead to overfitting.

When combining two sub-expressions, use scaling operators as the outermost operator on the sub-expressions. However, before combining expressions of Alphas, please read
Why is linear combination of expressions in one Alpha not recommended?
- [code_template] `rank(ts_rank(data field))” is preferable to “ts_rank(rank(data field))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
