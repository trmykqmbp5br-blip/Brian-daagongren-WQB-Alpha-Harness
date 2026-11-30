---
title: "[GLB Theme] On Dealing With FX In Multi-Currency Regions"
type: forum_insight
permalink: memory/forum_insights/forum_19381139332503_-glb-theme-on-dealing-with-fx-i
item_id: 19381139332503
votes: 0
tags: [forum, general]
---

# [GLB Theme] On Dealing With FX In Multi-Currency Regions

## Observations
- [summary] Introduction

With the launch of GLB, we have yet another region with multiple currencies across the instruments within the same region. Other such regions include EUR and ASI.

When dealing with such regions, we need to be aware of the effects of the different currencies on our Alphas.

There are two main effects that arise from differing currencies: 1) differing range in currencies, 2) differing volatility in currencies.

Recipes For Mitigating Effects From Different Currencies

Suppose we have a simple hypothesis, our belief is that stocks that have higher revenue than their peers should have their prices appreciate relative to their peers, and vice versa.

We implement that Alpha with
revenue

Effect:
Differing Ranges In Currencies

Mitigating Recipe:
Time Series Operators

Example Implementation:
ts_rank(revenue, d)

Implementation Effect:
Transform range of the raw currency data field into the same range by doing temporal comparison across the same currency (and instrument)

Mitigating Recipe:
Cross Sectional Operators

Example Implementation:
groups = (exchange + 1)*1000 + industry; group_scale(revenue, densify(groups))

Implementation Effect:
Transform range of the raw currency data field into the same range by doing cross-sectional comparison across the same currency (and instrument).

Notes:
We can create custom groupings of double or even triple sorts by shifting the indices of the groups. This allows us to first group stocks of the same currency into the same group and then further group them into sector/industry/subindustry groupings that can aid our cross-sectional Alpha. The trick here is to add 1 to the 0 index in the exchange group, so that we can scal
- [code_template] `ts_rank(revenue, d)`
- [code_template] `group_scale(revenue, densify(groups))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
