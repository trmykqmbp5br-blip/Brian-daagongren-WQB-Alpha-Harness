---
title: "What I Have Learnt So Far as an Aspiring BRAIN Consultant"
type: forum_insight
permalink: memory/forum_insights/forum_37936045943959_what-i-have-learnt-so-far-as-an
item_id: 37936045943959
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight]
---

# What I Have Learnt So Far as an Aspiring BRAIN Consultant

## Observations
- [summary] So far, I’ve spent time engaging with educational videos, tutorials, and the BRAIN platform documentation to build a good solid foundation. Through this, I have learned that an alpha is essentially a mathematical model designed to predict future price movements of financial instruments. Creating an alpha starts with identifying a potential market inefficiency, then applying that idea to a selected group of stocks (the alpha universe). From there, it involves defining buy and sell decisions, allocating capital, translating the idea into code, and finally backtesting it by running simulations on the BRAIN platform to evaluate its performance.

I have also learned how to interpret and improve simulation results, especially the in-sample performance, which indicate how an alpha performs over a five-year in-sample period. Understanding these key parameters has been crucial in refining my alphas to meet required thresholds. These include the Sharpe ratio, which measures return relative to risk. To improve Sharpe, I learned to reduce volatility using time-series operators, filter out noise, and avoid weight concentration by using functions like rank() and ts_rank(), and keeping truncation at or below 0.1. A strong alpha typically has a Sharpe ratio above 1.25, weight concentration below 10%, fitness above 1, and turnover under 70%, with weights well distributed across instruments. These benchmarks have helped guide how I evaluate and improve my strategies as I continue learning.
- [code_template] `rank() and ts_rank()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
