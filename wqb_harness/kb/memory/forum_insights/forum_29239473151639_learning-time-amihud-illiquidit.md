---
title: "Learning Time; AMIHUD ILLIQUIDITY RATIO"
type: forum_insight
permalink: memory/forum_insights/forum_29239473151639_learning-time-amihud-illiquidit
item_id: 29239473151639
votes: 0
tags: [forum, general]
---

# Learning Time; AMIHUD ILLIQUIDITY RATIO

## Observations
- [summary] The
Amihud Illiquidity Ratio
is a financial metric developed by Yakov Amihud.

It is used to measure market illiquidity and its impact on asset prices. This ratio evaluates how much the price of a stock moves relative to the volume of trades. It is particularly useful for assessing the cost of trading in markets with low liquidity  [
ILLIQUID_MINVOL1M
Universe].

The Amihud Illiquidity Ratio can be expressed as:

Illiquidity Ratio
= Absolute Returns/
Dollar Volume
IMPLEMENTATION IN BRAIN

Absolute_returns=abs(ts_delta(close,1)); #Daily absolute returns

Dollar_volume=multiply(volume,close); #Convert Raw volume to dollar volume

Daily_Illiquidity=divide(Absolute_returns,Dollar_volume);

Amihud_Ratio=ts_mean(Daily_illiquidity,20) ;#
To smooth th
- [code_template] `ts_delta(close,1))`
- [code_template] `ts_mean(Daily_illiquidity,20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
