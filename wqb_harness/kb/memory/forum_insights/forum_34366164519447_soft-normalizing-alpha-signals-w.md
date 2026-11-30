---
title: "Soft-normalizing alpha signals with sigmoid(x)"
type: forum_insight
permalink: memory/forum_insights/forum_34366164519447_soft-normalizing-alpha-signals-w
item_id: 34366164519447
votes: 0
tags: [forum, concentrated_weight]
---

# Soft-normalizing alpha signals with sigmoid(x)

## Observations
- [summary] The
sigmoid(x)
function, commonly expressed in logistic form, is:

sigmoid(x) = 1 / (1 + exp(−x))​

Widely used in machine learning,
sigmoid()
plays a key role in alpha modeling by smoothing and compressing signal ranges. When input signals have large magnitudes or contain outliers, passing them through
sigmoid()
limits extreme effects, making the alpha more stable and less distorted by noise.

In trading strategies,
sigmoid()
also maps signals into a probability-like range, which is particularly useful for building condition-based logic or combining multiple expressions with soft weighting.

Example:

`sigmoid ( zscore ( delta (close, 1 )))`

This expression calculates 1-period price change, normalizes it with
zscore()
, and transforms it into a probability-like signal using
sigmoid()
. The result is a stable, sm
- [code_template] `zscore ( delta (close, 1 )))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
