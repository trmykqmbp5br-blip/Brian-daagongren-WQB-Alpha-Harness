---
title: "【Alpha Idea】当经典异象失灵时：USA应计因子实测失效记录与盈利能力动量在ASI的因子化（附5组消融）"
type: forum_insight
permalink: memory/forum_insights/forum_43622167691287_-alpha-idea-usa
item_id: 43622167691287
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, low_margin]
---

# 【Alpha Idea】当经典异象失灵时：USA应计因子实测失效记录与盈利能力动量在ASI的因子化（附5组消融）

## Observations
- [summary] 先说结论

把「盈利能力的
改善速度
」而不是「盈利能力水平」作为信号：
`group_rank(ts_delta(ts_zscore(return_assets,252),252), subindustry)`
，在 ASI / MINVOL1M / D1 下拿到
Sharpe 2.42 / Fitness 1.30 / 换手 8.6% / 最大回撤 1.76%
，全部提交检查通过（alpha ID: 78NQPe21）。而同一底层变量的经典版本——USA 应计异象
`-zscore((income - cashflow) / assets)`
——实测
Sharpe -0.72
（YPbm3jVJ），彻底失效。本文完整记录「经典异象失灵 → 换角度重构 → 消融定位关键变量」的全过程，所有数字均来自本人账号可复查的真实模拟。

目录：一、核心 Idea ｜ 二、数据处理 ｜ 三、实现方式（含年度分解与消融表）｜ 四、潜在可抽象的模板 ｜ 五、改进迭代与思考

一、核心 Idea

灵感来源：
Sloan (1996, The Accounting Review) 的应计异象：盈利中现金含量低（应计偏高）的公司，未来收益更差。我最初的计划就是复现这条经典逻辑。

为什么这个逻辑可能带来超额收益：
应计与盈利动量共享同一个底层变量——会计盈利与经营现金流的相对强弱，但方向相反：应计高 = 盈利靠应计撑 = 质量差；而「ROA 正在加速」= 盈利质量改善的动量。市场对盈利「水平」的定价很快，但对「改善速度」的定价更慢——加速度类因子的信息传导存在结构性滞后，这正是超额收益可能的来源。

实测转折：
应计水平因子在 USA 上 2026 年实测为负（详见第五部分），于是我把同一底层变量翻转成「盈利改善动量」重新构造，并在 ASI 上找到了有效形态。

二、数据处理

数据集选择：
return_assets / return_equity 来自
fundamental23（Fundamental Point in Time Data）
，字段定义即 ROA / ROE，MATRIX 类型，ASI MINVOL1M 下 coverage = 1.0。特意选 PtT 版本而不是普通 fundamental 字段，核心原因是
时点正确性
：PtT 按公告日对齐历史数据，避免财报重述带来的前视偏差。对照实验里失败的 USA 版本用的是 fundamental6 的 income / cashflow / assets。

处理链：
ts_zscore(x, 252) 把 ROA 转成相对自身一年历史的标准化分数（顺带消除各行业 ROA 水平差异）→ ts_delta(·, 252) 取一年改善量（加速度）→ group_rank(·, subindustry) 在子行业内转成截面排名。没有加 winsorize：zscore → delta → rank 的链路天然把极端值压制在排名操作内部，实测权重集中检查直接通过。

三、实现方式

最终表达式（settings：ASI / MINVOL1M / Delay 1 / decay 2 / STATISTICAL 中性化 / truncation 0.02 / pasteurization ON）：

`group_rank(ts_delta(ts_zscore(return_assets, 252), 252), subindustry)`

IS 指标（78NQPe21）：Sharpe 2.42，Fitness 1.30，Turnover 8.6%，Margin 8.4bps，年化收益 3.6%，最大回撤 1.76%，多空持仓 1750/1833 只。

年度分解
（信号强弱的时序结构一目了然）：

年份

2014

2015

2016

2017

2018

2019

2020

2021

2022

2023
- [code_template] `group_rank(ts_delta(ts_zscore(return_assets,252),252), subindustry)`
- [code_template] `zscore((income - cashflow) / assets)`
- [code_template] `ts_zscore(x, 252) 把 ROA 转成相对自身一年历史的标准化分数（顺带消除各行业 ROA 水平差异）→ ts_delta(·, 252) 取一年改善量（加速度）→ group_rank(·, subindustry)`
- [code_template] `group_rank(ts_delta(ts_zscore(return_assets, 252), 252), subindustry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
