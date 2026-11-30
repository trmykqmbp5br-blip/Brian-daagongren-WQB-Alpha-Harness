---
title: "Getting Started with Price Volume Data: Tips for Beginners"
type: forum_insight
permalink: memory/forum_insights/forum_28829943606679_getting-started-with-price-volum
item_id: 28829943606679
votes: 0
tags: [forum, general]
---

# Getting Started with Price Volume Data: Tips for Beginners

## Observations
- [summary] Hi everyone,

After spending time researching and engaging with the community, I’ve learned a lot about building good signals using price-volume data. For beginners who aren’t sure where to start, here’s a straightforward approach that worked for me:

Start with Simple Ideas in Price Reversion:

`ts_delta(close, 1)`

`ts_delta(close, 3)`

These are great starting points for understanding how price changes over time.

Move on to More Complex Ideas:

As you get comfortable, you can experiment with ideas like:

`(-1 * rank(Ts_Rank(close, 5)) * rank(close / open))`

This builds on the basics and opens the door to more robust signals for your models.

Hope these examples help you on your journey. Don’t hesitate to share your thoughts or any variations you come up with!

Good luck! 🚀
- [code_template] `ts_delta(close, 1)`
- [code_template] `ts_delta(close, 3)`
- [code_template] `rank(Ts_Rank(close, 5)) * rank(close / open))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
