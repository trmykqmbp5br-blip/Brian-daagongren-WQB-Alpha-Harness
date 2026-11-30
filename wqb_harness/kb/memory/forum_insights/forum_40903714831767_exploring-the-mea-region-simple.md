---
title: "Exploring the MEA Region: Simple Atoms with Low Self-Correlation"
type: forum_insight
permalink: memory/forum_insights/forum_40903714831767_exploring-the-mea-region-simple
item_id: 40903714831767
votes: 0
tags: [forum, low_fitness, self_correlation]
---

# Exploring the MEA Region: Simple Atoms with Low Self-Correlation

## Observations
- [summary] The MEA (Middle East and Africa) region is one of the newer research regions on WorldQuant BRAIN, grouping selected Middle Eastern and North African markets into a single investable universe. What makes it particularly interesting is that it offers a distinct set of country exposures that differ significantly from more established regions like USA, EUR, or ASI.

Why MEA stands out for alpha research

One of the most notable things I've found when researching MEA is how well it responds to
simple, single-dataset alphas (atoms)
. Unlike more mature regions where signals tend to be crowded and self-correlated, MEA offers a relatively clean slate — basic expressions combining a data field with straightforward operators like
`ts_rank`
,
`rank`
, or
`ts_zscore`
can generate alphas that pass submission checks with strong fitness scores.

Low self-correlation as a key advantage

Self-correlation is one of the harder submission hurdles in other regions. In MEA, I've consistently found that atom-style alphas — built on a single dataset with minimal transformation — tend to be naturally decorrelated from each other. This makes it easier to build a diverse portfolio of submitted alphas without running into the self-correlation penalty.

A simple template that works

A good starting point for exploring MEA:

`expression = f"rank(ts_delta({field}, 5))"`

Datasets worth exploring in MEA

Fundamental and analyst datasets tend to translate well. Since the market structure is different from Western markets, signals based on valuation and analyst estimates tend to have more predictive power before they get arbitraged away.

Key takeaway

If you haven't explored MEA yet
- [code_template] `rank(ts_delta({field}, 5))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
