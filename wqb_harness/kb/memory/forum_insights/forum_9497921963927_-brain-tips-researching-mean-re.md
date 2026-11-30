---
title: "[BRAIN TIPS] Researching mean reversion without using moving averages"
type: forum_insight
permalink: memory/forum_insights/forum_9497921963927_-brain-tips-researching-mean-re
item_id: 9497921963927
votes: 0
tags: [forum, general]
---

# [BRAIN TIPS] Researching mean reversion without using moving averages

## Observations
- [summary] If the price of a stock always goes up, it will become infinite (assuming finite changes).
If the price always goes down, it will become negative (assuming finite changes).
Of course, neither situation can actually happen — “always” is not possible. As a result, if the price recently went up, it may be more likely to go down, or “revert,” in the near future.
To write a “reversion” alpha is to define the first two sentences above, and to do that you need to answer the following questions: What is “went up”? Relative to what? How is difference measured? What is “always,” and when does “not always” end?
Here is one way to express that: -(close – ts_delay(close, 1))
You can substitute data, arguments and operators in the expression above, as well as extend the graph of operations, while keeping a substantial portion of signs for different instruments and days to get all possible reversion alphas.
Historically, people have used the moving average of prices to try to express this signal, since it allows them to trade less and try to make money after fees without separating alpha from trading. The moving average is a technical indicator and as such is more of a trading implementation.
- [code_template] `ts_delay(close, 1))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
