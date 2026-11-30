---
title: "How to use vector_neut and it's importance"
type: forum_insight
permalink: memory/forum_insights/forum_43464738370839_how-to-use-vector_neut-and-it-s
item_id: 43464738370839
votes: 0
tags: [forum, low_sharpe, self_correlation]
---

# How to use vector_neut and it's importance

## Observations
- [summary] vector_neut is underrated

Spent weeks fighting correlation on every alpha I built. Multiplying ranked signals kept producing the same thing over and over, and submission kept failing even when Sharpe looked fine.

Then I actually understood what vector_neut does. You give it two signals, it gives you back the first one with the second one's influence removed.
If your multiply(rank(A) ,rank(B) alphas keep failing, swap it for vector_neut(rank(A), rank(B)) and see what happens.Don't rank the output again. It's already neutralised across the cross-section. Adding another rank on top just undoes some of the work.
- [code_template] `rank(A) ,rank(B) alphas keep failing, swap it for vector_neut(rank(A), rank(B))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
