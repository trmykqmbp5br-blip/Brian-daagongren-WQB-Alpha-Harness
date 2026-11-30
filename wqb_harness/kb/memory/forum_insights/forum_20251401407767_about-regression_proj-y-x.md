---
title: "about regression_proj (Y, X) 定义"
type: forum_insight
permalink: memory/forum_insights/forum_20251401407767_about-regression_proj-y-x
item_id: 20251401407767
votes: 0
tags: [forum, general]
---

# about regression_proj (Y, X) 定义

## Observations
- [summary] regression_proj (Y, X)

The operator conducts the cross-sectional regression on the stocks with Y as target and X as the independent variable; Parameters 'a' and 'b' are calculated and then final output is computed for each of the stocks as (a+ (b*X))

Example
:

"-returns-regression_proj (-returns, ts_stddev(returns,20))" is equivalent to regression_neut (-returns, close)

这里面的例子正确嘛？回测了一下并不等价，ts_stddev(returns,20)如果替换成close比较容易理解
- [code_template] `regression_proj (Y, X)`
- [code_template] `regression_proj (-returns, ts_stddev(returns,20))" is equivalent to regression_neut (-returns, close)`
- [code_template] `ts_stddev(returns,20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
