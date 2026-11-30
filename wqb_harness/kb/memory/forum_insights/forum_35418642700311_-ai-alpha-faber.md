---
title: "【AI生成直通不通过】【Alpha灵感】Faber动量择时策略的实证分析与挑战"
type: forum_insight
permalink: memory/forum_insights/forum_35418642700311_-ai-alpha-faber
item_id: 35418642700311
votes: 0
tags: [forum, general]
---

# 【AI生成直通不通过】【Alpha灵感】Faber动量择时策略的实证分析与挑战

## Observations
- [summary] 理论来源：
Mebane T. Faber, "Relative Strength Strategies for Investing"

摘要：
本研究旨在对Mebane Faber的经典动量与趋势择时策略进行实证复现。我们以美股
`TOP3000`
股票池为研究对象，在2018年至2023年的回测区间内，系统性地构建并测试了策略的两个核心组成部分：一个多空动量因子和一个市场择时过滤器。研究过程揭示了从理论到实践的几个关键挑战，包括多空信号的正确构建方法，以及市场代理指标（Market Proxy）在择时有效性中的决定性作用。本报告将详细阐述我们的测试迭代过程、关键发现以及对未来研究方向的探讨。

一、 核心理论与研究设计

Mebane Faber的策略框架包含两个关键部分：

相对强度（动量）
：构建一个投资组合，做多近期表现强势的资产，同时做空近期表现弱势的资产。

趋势跟踪（择时）
：引入一个市场过滤器，仅当市场整体处于上升趋势时才保持上述多空头寸；当市场转为下降趋势时，则清仓规避系统性风险。

我们的研究设计遵循此框架，分为以下步骤：

构建一个稳健的多空动量因子作为策略基准。

构建一个市场择时过滤器。

将两者结合，并评估最终策略的性能，特别是其在市场压力期（如2020年和2022年）的风险控制能力。

二、 实证分析过程与结果

2.1 基准多空动量因子的构建

为构建一个有效的多空动量策略，我们首先需要生成一个以0为中心、能产生均衡多空头寸的信号。

初步尝试与修正：
最初的尝试发现，简单的动量信号 (
`ts_delta`
) 会导致策略几乎只做多而不做空。这是因为在一个长期上涨的市场，大部分股票的绝对动量值为正。

解决方案：
我们采用
`quantile`
函数对原始动量信号进行截面正态化处理。该方法能有效地将信号转换为以0为中心、分布均匀的多空信号，确保了策略的市场中性。

基准策略代码：

`ret_1m = ts_delta(close, 21);
ret_3m = ts_delta(close, 63);
ret_6m = ts_delta(close, 126);
ret_9m = ts_delta(close, 189);
ret_12m = ts_delta(close, 252);
combination_momentum = ret_1m + ret_3m + ret_6m + ret_9m + ret_12m;
quantile(combination_momentum)`

基准策略回测表现：
该基准策略在部分年份表现良好，但未能规避2020年初的“动量崩盘”，当年录得
-15.75%
的回报，整体最大回撤高
- [code_template] `ts_delta(close, 21)`
- [code_template] `ts_delta(close, 63)`
- [code_template] `ts_delta(close, 126)`
- [code_template] `ts_delta(close, 189)`
- [code_template] `ts_delta(close, 252)`
- [code_template] `quantile(combination_momentum)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
