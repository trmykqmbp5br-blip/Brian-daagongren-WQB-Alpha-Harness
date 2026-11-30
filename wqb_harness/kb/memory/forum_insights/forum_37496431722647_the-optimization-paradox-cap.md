---
title: "The Optimization Paradox: CAP & CSAP"
type: forum_insight
permalink: memory/forum_insights/forum_37496431722647_the-optimization-paradox-cap
item_id: 37496431722647
votes: 0
tags: [forum, low_sharpe, concentrated_weight]
---

# The Optimization Paradox: CAP & CSAP

## Observations
- [summary] The Optimization Paradox: Are We Improving CAP and CSAP, or Just Overfitting?

In the WorldQuant BRAIN ecosystem, the holy grail is a high
CSAP
(the performance of the alphas you select) and a stable
CAP
(the weighted performance of that combination).

We spend hours tweaking Selection Expressions (
`sharpe > 1.25`
) and Combo Expressions (
`rank(returns) * rank(safety)`
) to push these numbers higher. But are these "improvements" real, or are we just painting targets around arrow holes?

1. The CSAP Trap: Selecting for Past Glory

To improve
Combined Selected Alpha Performance
, the standard instinct is to tighten the filter:
“Only select alphas with Sharpe > 2.0 and Returns > 20%.”

The Flaw:
This is pure hindsight bias. By filtering strictly for high historical performance, you aren't selecting strategies that
will
work; you are selecting strategies that
have
worked.
- [code_template] `rank(returns) * rank(safety)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
