---
title: "[Guide] Building Alphas with ts_corr()"
type: forum_insight
permalink: memory/forum_insights/forum_35292353195287_-guide-building-alphas-with-ts_
item_id: 35292353195287
votes: 0
tags: [forum, high_turnover, concentrated_weight, low_margin]
---

# [Guide] Building Alphas with ts_corr()

## Observations
- [summary] The function
`ts_corr(x, y, d)`
measures the correlation between
x
and
y
over
d
days. Here are a few ways I’ve found it useful when designing alphas:

Correlation with returns
: Test how strongly a dataset correlates with returns. The stronger the correlation, the more weight it deserves in your alpha.

Great for illiquid regions
: On less liquid regions, correlation-based alphas tend to have lower turnover, smaller costs, and higher margins.

As an operator for optimization
: You don’t need to use
`ts_corr()`
as a final alpha — it can also help refine others. For example, if an alpha is negatively correlated with current returns, that might indicate it’s weak. Combining with operators like
`hump()`
can help adjust holding logic.

Personal observation
: I’ve had the most consistent results using
`ts_corr()`
in the
EUR region

👉 Has anyone else experimented with correlation-based alphas? Would love to hear if your results line up across different regions.
- [code_template] `ts_corr(x, y, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
