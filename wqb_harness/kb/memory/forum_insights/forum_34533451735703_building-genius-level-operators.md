---
title: "Building Genius-Level Operators from Base Operators - ts_ir"
type: forum_insight
permalink: memory/forum_insights/forum_34533451735703_building-genius-level-operators
item_id: 34533451735703
votes: 0
tags: [forum, general]
---

# Building Genius-Level Operators from Base Operators - ts_ir

## Observations
- [summary] In this series, we explore how to construct advanced Genius-level operators using only base operators. The goal is to help you implement complex ideas even if you haven’t unlocked Genius-level functionality yet.

🔹 Today’s focus (Fourth Operator in the Series): ts_ir(x, d)
The ts_ir operator is a time-series Information Ratio operator. It measures how strong a signal is relative to its variability, making it an extremely useful operator for evaluating signals over a rolling window.

Formula:

ts_ir(x, d) = ts_mean(x, d) / ts_std_dev(x, d)

ts_mean(x, d) →  Average value of x for the past d days.

ts_std_dev(x, d) → Standard deviation of x for the past d days.

By combining just the time-series mean and time-series standard deviation, we can replicate the functionality of ts_ir. This allows you to measure signal strength normalized by risk/volatility, even without direct access to the ts_ir operator.

Stay tuned—this is the fourth operator in the series. More Genius-level operator breakdowns are on the way. Keep experimenting and happy learning!
- [code_template] `ts_ir(x, d)`
- [code_template] `ts_ir(x, d) = ts_mean(x, d) / ts_std_dev(x, d)`
- [code_template] `ts_mean(x, d)`
- [code_template] `ts_std_dev(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
