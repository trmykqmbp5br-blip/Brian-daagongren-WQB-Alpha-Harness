---
title: "Python Alpha 挖掘方法总结：从操作符扩展到系统性扫描"
type: forum_insight
permalink: memory/forum_insights/forum_41111173223575_python-alpha
item_id: 41111173223575
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation]
---

# Python Alpha 挖掘方法总结：从操作符扩展到系统性扫描

## Observations
- [summary] 最近在用 Python Alpha 做因子研究，整理一些方法和踩坑经验，希望能帮到同样在探索 Python Alpha 的同学。

一、Python Alpha 的核心优势：44 个扩展操作符

FastExpr 没有覆盖的操作符，在 Python Alpha 中可以用自定义函数实现。以下是主要分类：

趋势类：
EMA、DEMA、MACD、PPO、DPO — 比 ts_decay_exp_window 更灵活

动量类：
RSI（Wilder 平滑）、MFI（量价结合 RSI）、ROC

波动率类：
ATR、NATR、Bollinger %B、Bandwidth、Keltner %B — 对比 ts_std_dev 能捕捉跳空缺口

超买超卖：
Stochastic %K/%D、Williams %R、CCI

量价类：
VWAP 偏离、OBV、ADX、Aroon Oscillator

完整源码已在社区技术分享中公开（brain_operators_extended.py），可直接用于 BRAIN Python Alpha 回测框架。

二、统计/计量操作符 — Alpha 质量评估利器

这些操作符在 FastExpr 中没有直接对应，但对因子研究非常有用：

Hurst 指数：
H<0.5 均值回复，H>0.5 趋势，用于判断策略类型

半衰期：
OU 过程半衰期（天），配
- [code_template] `ts_delta(A, 3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
