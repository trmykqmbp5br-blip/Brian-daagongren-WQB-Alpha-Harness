---
title: "[BRAIN TIPS] Improve your alphas with Signal Smoothing"
type: forum_insight
permalink: memory/forum_insights/forum_14588500172567_-brain-tips-improve-your-alphas
item_id: 14588500172567
votes: 0
tags: [forum, concentrated_weight]
---

# [BRAIN TIPS] Improve your alphas with Signal Smoothing

## Observations
- [summary] What is smoothing?
Smoothing is a technique used to capture patterns in the data while leaving out noise, or lessen the effects of extreme value data point in your alpha.

Smoothing on BRAIN platform:
We can apply the idea of Smoothing for the alpha on BRAIN using three simple ways:

Transformational Operators:

Example
:

tanh(-ts_delta(close,2)

Idea explanation:

-        This is a simple price-reversion based alpha

-        But with using the
Hyperbolic tangent function
you can lessen the weights for stocks with extreme price swing between the close price of the two days.

-      There are other transformational operators with the same smoothing effect:
sigmoid
,
arc_tan
, or arithmetic operators:
log
,
s_log_1p

Cross Sectional Operators:

Example
:

rank(-ts_delta(close,2))

Idea explanation:

-        This is the same idea as the above example

-        The rank operator ranks the value of the input data x for the given stock among all instrume
- [code_template] `ts_delta(close,2)`
- [code_template] `rank(-ts_delta(close,2))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
