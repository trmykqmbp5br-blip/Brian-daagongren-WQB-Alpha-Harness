---
title: "[BRAIN TIPS] Using Relationship Data for Equity"
type: forum_insight
permalink: memory/forum_insights/forum_14264016776087_-brain-tips-using-relationship
item_id: 14264016776087
votes: 0
tags: [forum, general]
---

# [BRAIN TIPS] Using Relationship Data for Equity

## Observations
- [summary] The relationship data for equity dataset outputs various classifications and grouping of instruments based on company connections. There are 2 common ways in which we can use
relationship data
, and that depend on the type of the datafield, whether it is in group form or matrix form.

For Group Form

We can apply what we have learnt in custom neutralization, read more about it
here

Custom neutralization allows you to neutralize your alpha on a self-defined group with the expression:
group_neutralize(alpha, group)

Most of grouping fields are
sparse
, thus we suggest using the densify function such as
group_neutralize(alpha, densify(group))
to avoid error while using group operators.

For example, we can take
group_neutralize(ts_delay(close,2), densify(pv13_h2_sector))

For Matrix Form

Rel_num_comp is an example of a relationship data given in matrix form, with each row representing one data and each column representing one stock. Rel_num_comp measures the total number of companies conducting similar business to the subject company.

Example of Hypothesis: If the ratio of the company’s sales to the number of competitors is growing, then the stock price should increase.

Following the above steps an alpha could be:
rank(sales/rel_num_comp)
- [code_template] `group_neutralize(alpha, group)`
- [code_template] `group_neutralize(alpha, densify(group))`
- [code_template] `group_neutralize(ts_delay(close,2), densify(pv13_h2_sector))`
- [code_template] `rank(sales/rel_num_comp)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
