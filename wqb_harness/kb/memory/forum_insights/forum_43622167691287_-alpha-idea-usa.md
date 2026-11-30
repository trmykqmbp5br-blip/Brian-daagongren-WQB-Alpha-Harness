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
应计与盈利动量共享同一个底层变量——会计盈利与经营现金流的相对强弱，但方向相反：应计
- [code_template] `group_rank(ts_delta(ts_zscore(return_assets,252),252), subindustry)`
- [code_template] `zscore((income - cashflow) / assets)`
- [code_template] `ts_zscore(x, 252) 把 ROA 转成相对自身一年历史的标准化分数（顺带消除各行业 ROA 水平差异）→ ts_delta(·, 252) 取一年改善量（加速度）→ group_rank(·, subindustry)`
- [code_template] `group_rank(ts_delta(ts_zscore(return_assets, 252), 252), subindustry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
