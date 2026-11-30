---
title: "CombineHow to use “group_cartesian_product(g1, g2)” to create a alpha?"
type: forum_insight
permalink: memory/forum_insights/forum_33370333775767_combinehow-to-use-group_cartesi
item_id: 33370333775767
votes: 0
tags: [forum, general]
---

# CombineHow to use “group_cartesian_product(g1, g2)” to create a alpha?

## Observations
- [summary] The
`group_cartesian_product(g1, g2)`
operator in WorldQuant's Alpha Research Platform performs a Cartesian product operation between two groups of factors (g1 and g2).
Here are some commonly used
`group`
fields in WorldQuantBrain
country,industry,subindustry,sector,market....

Functionality:

It creates all possible combinations between the factors in group g1 and the factors in group g2

For each combination, it generates a new factor that represents the interaction between the two original factors

This is useful for exploring potential interactions between different sets of factors

# Example usage:
g1 = [factor1, factor2]  # First group of factors
g2 = [factor3, factor4]  # Second group of factors
result = group_cartesian_product(g1, g2)  # Will produce factor1*factor3, factor1*factor4, factor2*factor3, factor2*factor4

When to use:

When you want to systematically test interactions between two distinct sets of factors

For exhaustive combination testing between different factor categories

To explore potential multiplicative relationships between factors
- [code_template] `group_cartesian_product(g1, g2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
