---
title: "【Alpha Idea】Industry-Neutral Momentum with Low Volatility Filter"
type: forum_insight
permalink: memory/forum_insights/forum_34625667508503_-alpha-idea-industry-neutral-mom
item_id: 34625667508503
votes: 0
tags: [forum, concentrated_weight]
---

# 【Alpha Idea】Industry-Neutral Momentum with Low Volatility Filter

## Observations
- [summary] This alpha is based on a 60-day price momentum factor. First, I compute
`ts_rank(returns, 60)`
as the base momentum signal. Then I adjust it at the industry level by taking the cap-weighted industry mean and calculating each stock’s deviation from its peers. The signal is constructed by combining the industry momentum and the negative deviation, followed by a manual industry neutralization (subtracting the cap-weighted industry mean of the signal).

On top of that, I apply a
low-volatility filter
: only stocks with 60-day volatility rank below 0.6 are kept in the final signal. This aims to focus on more stable stocks while still capturing momentum effects.

The backtest shows strong and consistent performance between 2018–2022, while 2023 results turn negative (likely due to momentum reversal or changing market regimes).

💡 I’m sharing this idea with the hope that others in the community might refine or extend it further — for example by testing adaptive volatility thresholds, additional volume/cap filters, or smoothing methods. Feedback and thoughts are very welcome!
- [code_template] `ts_rank(returns, 60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
