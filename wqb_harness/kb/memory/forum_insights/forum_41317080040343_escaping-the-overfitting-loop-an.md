---
title: "Escaping The Overfitting Loop and Ways an alpha will present good results in Out-of-Sample."
type: forum_insight
permalink: memory/forum_insights/forum_41317080040343_escaping-the-overfitting-loop-an
item_id: 41317080040343
votes: 0
tags: [forum, general]
---

# Escaping The Overfitting Loop and Ways an alpha will present good results in Out-of-Sample.

## Observations
- [summary] How to Think About Out-of-Sample

You cannot guarantee OS performance, only increase the probability of robustness.

-Simple structures are often the perfect signals, three operators max and one datafield. A simple structure without noise.

The structure is also more important to showcase the intuition and stability across universes and parameters.

Example: alpha = rank(-ts_delta(close, 5))

trade_when( volume > ts_mean(volume, 20),alpha,0)

NOTE: For you to know the replication of the out-sample perfomance, you must simulate your alphas with a 2 year test period.

You can distinguish the difference in the images.

Escaping the overfitting loop.

You simply have to learn and understand how to use operators so as to use them in their destined purpose.
- [code_template] `rank(-ts_delta(close, 5))`
- [code_template] `trade_when( volume > ts_mean(volume, 20),alpha,0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
