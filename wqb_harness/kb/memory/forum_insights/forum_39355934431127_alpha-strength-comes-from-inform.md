---
title: "Alpha Strength Comes from Information Density, Not Complexity"
type: forum_insight
permalink: memory/forum_insights/forum_39355934431127_alpha-strength-comes-from-inform
item_id: 39355934431127
votes: 0
tags: [forum, low_margin]
---

# Alpha Strength Comes from Information Density, Not Complexity

## Observations
- [summary] A complex alpha doesn’t mean more information — often it means diluted information.

What I’ve noticed:

Adding unrelated fields reduces signal-to-noise ratio

Repeated transformations reduce marginal contribution

Over-layering compresses useful variation

Better approach:

Start with one strong hypothesis

Maximize information extraction from that field

Only add components if they introduce
new
information

A simple structure like:
rank(ts_zscore(x, 60))

can outperform a 6-operator expression if the signal is clean.

The goal is not to add more — it’s to extract more from less.
- [code_template] `rank(ts_zscore(x, 60))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_MARGIN]]
