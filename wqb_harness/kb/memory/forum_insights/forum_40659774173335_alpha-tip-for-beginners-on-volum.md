---
title: "Alpha Tip For Beginners on Volume Momentum"
type: forum_insight
permalink: memory/forum_insights/forum_40659774173335_alpha-tip-for-beginners-on-volum
item_id: 40659774173335
votes: 0
tags: [forum, general]
---

# Alpha Tip For Beginners on Volume Momentum

## Observations
- [summary] Volume momentum in one expression:

sqrt(rank(ts_mean(volume, 5) / ts_mean(volume, 240)))

Short-term avg volume ÷ long-term avg volume. When the ratio > 1, the stock is seeing a surge in activity a classic momentum signal.

Flip the ratio and you are betting on mean-reversion instead. Small change, completely different hypothesis.

Always know which direction you are trading
- [code_template] `rank(ts_mean(volume, 5) / ts_mean(volume, 240)))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
