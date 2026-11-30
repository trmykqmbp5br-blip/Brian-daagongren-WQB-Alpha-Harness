---
title: "Your Alpha Has a Good Idea but Poor Performance? Try These 4 Adjustments"
type: forum_insight
permalink: memory/forum_insights/forum_43314466799895_your-alpha-has-a-good-idea-but-p
item_id: 43314466799895
votes: 0
tags: [forum, general]
---

# Your Alpha Has a Good Idea but Poor Performance? Try These 4 Adjustments

## Observations
- [summary] Sometimes an alpha has a reasonable economic idea but does not perform as expected. Before abandoning it, try testing a few changes.

1. Adjust the lookback

A short lookback may capture recent movements, while a longer one may capture slower trends.

Example:

`ts_rank(close, 10)`

versus

`ts_rank(close, 60)`

2. Change the neutralization

If an alpha is heavily exposed to market-wide or sector movements, testing a different neutralization approach may help you understand whether the signal is capturing its intended effect.

3. Try a different dataset

Two datasets may describe related concepts but contain different information. For example, a price-based signal and a fundamental signal may behave differently even when they are both used to study value or momentum.

4. Reduce unnecessary complexity

Adding more operators does not automatically make an alpha better. Sometimes a simpler expression is easier to understand and more robust.

Example research process:

`Original alpha
↓
Change lookback
↓
Test neutralization
↓
Compare another dataset
↓
Evaluate performance`

Remember:
Change one major component at a time. Otherwise, you may not know which adjustment caused the improvement or deterioration.

Discussion:
What is the first thing you change when an alpha is not performing well—lookback, dataset, neutralization, or something else?
- [code_template] `ts_rank(close, 10)`
- [code_template] `ts_rank(close, 60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
