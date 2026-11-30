---
title: "How to create Single Dataset Alphas?"
type: forum_insight
permalink: memory/forum_insights/forum_25905476626839_how-to-create-single-dataset-alp
item_id: 25905476626839
votes: 0
tags: [forum, low_sharpe, low_2y_sharpe]
---

# How to create Single Dataset Alphas?

## Observations
- [summary] Creating Single Dataset Alphas requires a thorough understanding of the dataset you are working with. Since you are limited to using data fields from a chosen dataset, it is crucial to review the types of data fields available—whether they are raw data, ratios, ranks, scores, etc.

Once you have reviewed the dataset offerings, think about how you can effectively use operators such that you use datapoints only from the available dataset.

This approach of understanding the dataset and sound selection of operators is crucial for finding submittable Alphas. For each kind of data, you can create a custom template or framework that makes logical sense. To know more about how to potentially create sound Alpha Templates, check out this series on Alpha Templates:
https://support.worldquantbrain.com/hc/en-us/community/posts/24472586368279--Alpha-Template-Collections-Continuously-Update

Also please note that Single Dataset Alphas also have a slightly relaxed
submission criteria
. For such Alphas, rather than clearing IS Ladder Sharpe test, Alphas need to only clear certain limits for Last 2Y IS Sharpe.

Besides, below are some actionable tips that might be helpful in potentially improving Alpha Performance or reducing correlation:

trade_when() operator
: Eg: trade_when(ts_rank({datafield},252)>0.3,rank(ts_rank({datafield},252),-1)
rank(ts_rank()) can potentially place long positions on those stocks performing well recently.
In the above framework, we are potentially shortlisting those stocks whose datafield values signify decent performance recently.

Grouping operators:
Single or
- [code_template] `trade_when(ts_rank({datafield},252)>0.3,rank(ts_rank({datafield},252),-1)`
- [code_template] `rank(ts_rank())`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
