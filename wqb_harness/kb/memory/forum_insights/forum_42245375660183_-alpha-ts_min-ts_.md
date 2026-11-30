---
title: "【Alpha 研讨】超越简单极值：基于 ts_min / ts_max 的学术理论融合与高维 Alpha 构建范式"
type: forum_insight
permalink: memory/forum_insights/forum_42245375660183_-alpha-ts_min-ts_
item_id: 42245375660183
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# 【Alpha 研讨】超越简单极值：基于 ts_min / ts_max 的学术理论融合与高维 Alpha 构建范式

## Observations
- [summary] 概述

在 BRAIN 平台的算子库中，ts_min 和 ts_max 属于使用频率极高、看似基础但上限极高的时间序列极值算子。在论坛的不少开源模板中（如唐奇安通道表达式 industry_close / ts_max(industry_high, 100) 或 ts_arg_min 择时触发器），我们经常能看到它们的身影。

然而，如果仅仅把它们当作“寻找最高价/最低价”的工具，就大大低估了它们的量化价值。极值在金融学中天然代表着心理锚点、流动性边缘与波动率边界。本文将结合经典行为金融学与量化资产定价理论（如 52 周新高效应、Parkinson 极差模型、Stochastic 随机指标），系统性梳理 ts_min 与 ts_max
的底层数理逻辑，并给出 5 大高维 Alpha 构建范式。

一、 经典量化理论与极值算子的金融学逻辑

1. 52 周新高效应与锚定效应（Anchoring Bias & 52-Week High Effect）
- 学术渊源：George & Hwang (2004) 在 The 52-Week High and Momentum Investing 中指出，相比于单纯的过去收益率动量，股票价格接近 52 周最高价的程度（Price to 52-Week High）能够产生更强且更持久的溢价。
- 行为金融学解释：投资者存在“锚定效应”（Anchoring），倾向于将过去一年的最高价作为价值参考点。当股价接近 TS_MAX(high, 252) 时，即便公司基本面出现利好，投资者出于心理阻力抛售导致反应不足；一旦真正突破极值，阻力消失，产生强劲的突破动量。

2. 唐奇安通道与波动率挤压（Donchian Channel & Band Squeeze）
- 经典技术面理论：由 Richard Donchian 提出，构造上下轨道：
Upper = TS_MAX(high, N), Lower = TS_MIN(low, N)
- 量化本质：通道宽度 TS_MAX - TS_MIN 衡量了资产在过去 N 天的价格震幅区间（Price Channel Density）。在量化实战中，通道持续收缩（Squeeze）往往预示着市场分歧降至极低，随后极易爆发强烈的趋势行情。

3. 极差波动率与 Min-Max 规范化（Range-based Volatility & Stochastic Oscillator）
- Parkinson (1980) 极差模型：传统 TS_STD_DEV 仅依赖收盘价，丢弃了盘中最高/最低价信息。基于极值算子的极差估计量 ln(TS_MAX(high) / TS_MIN(low)) 能更快捕捉盘中流动性冲击与尾部风险。
- Stochastic %K（随机指标归一化）：
Scale(X) = (X - TS_MIN(X, d)) / (TS_MAX(X, d) - TS_MIN(X, d) + eps)
相较于 TS_ZSCORE（容易受肥尾异常值拉爆），Min-Max 归一化能天然将信号约束在 [0, 1] 之间，极大地稳定截面权重，降低截断损失（Truncation Loss）与 Turnover。

4. 极值时间天数与信息衰减（Temporal Distance to Extremes）
- 极值出现的时间点：结合 ts_arg_max / ts_arg_min，最近一次创 TS_MAX / TS_MIN 距离今天多久？若刚创新高（TS_ARG_MAX ≈ 0），动量强劲；若很久以前创新高而后阴跌，则是典型的阴跌反转/出货形态。

二、 BRAIN 平台高维 Alpha 构建 5 大范式

在 BRAIN 平台的“时间 (Time)
- [code_template] `ts_max(industry_high, 100)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
