---
title: "5 Essential Operators Every BRAIN Beginner Should Understand"
type: forum_insight
permalink: memory/forum_insights/forum_43314472281751_5-essential-operators-every-brai
item_id: 43314472281751
votes: 0
tags: [forum, general]
---

# 5 Essential Operators Every BRAIN Beginner Should Understand

## Observations
- [summary] One of the fastest ways to improve your alpha research is to understand what operators actually do.

Here are five useful operators to study:

1.
`ts_rank`
— Time-series ranking

Compares the current value of a field with its historical values over a lookback window.

`ts_rank(close, 20)`

Useful for exploring momentum and relative historical strength.

2.
`ts_delta`
— Change over time

Measures the difference between the current value and a previous value.

`ts_delta(close, 5)`

Useful for studying recent price changes.

3.
`ts_mean`
— Moving average

Calculates the average value over a specified historical window.

`ts_mean(close, 20)`

Useful for smoothing noisy data.

4.
`rank`
— Cross-sectional ranking

Ranks stocks relative to one another at a particular point in time.

`rank(close)`

Useful when you want to compare stocks across the universe.

5.
`group_rank`
— Group-relative ranking

Ranks stocks within a specified group, such as a sector.

`group_rank(close, sector) </`
- [code_template] `ts_rank(close, 20)`
- [code_template] `ts_delta(close, 5)`
- [code_template] `ts_mean(close, 20)`
- [code_template] `rank(close)`
- [code_template] `group_rank(close, sector)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
