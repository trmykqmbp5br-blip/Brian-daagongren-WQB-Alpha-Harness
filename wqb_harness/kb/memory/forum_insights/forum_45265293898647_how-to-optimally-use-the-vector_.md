---
title: "How to optimally use the Vector_neut() Operator"
type: forum_insight
permalink: memory/forum_insights/forum_45265293898647_how-to-optimally-use-the-vector_
item_id: 45265293898647
votes: 0
tags: [forum, low_sharpe, self_correlation]
---

# How to optimally use the Vector_neut() Operator

## Observations
- [summary] Syntax:
vector_neut(x, y)
What does it do?
The major use of this operator is to reduce/remove certain risk exposure (y) from your Alpha signal (x)
Put intuitively: imagine your Alpha has two parts:

the
unique insight
you intended to capture; and

an
unintended tilt
toward a known factor, such as momentum, volatility, size, liquidity, or another custom signal which may already be captured by other Alphas in your portfolio or might be deteriorating Alpha Sharpe or leading to drawdowns

vector_neut() aims to retain the first part while stripping out the second.

Why is this useful?
An Alpha can 
- [code_template] `vector_neut(x, y)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
