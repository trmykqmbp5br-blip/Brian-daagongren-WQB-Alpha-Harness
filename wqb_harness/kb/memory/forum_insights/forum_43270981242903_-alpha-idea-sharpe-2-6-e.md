---
title: "【Alpha Idea】当 Sharpe 2.6 仍提交失败：EUR 高拥挤信号因子的破墙复盘"
type: forum_insight
permalink: memory/forum_insights/forum_43270981242903_-alpha-idea-sharpe-2-6-e
item_id: 43270981242903
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, concentrated_weight, low_margin]
---

# 【Alpha Idea】当 Sharpe 2.6 仍提交失败：EUR 高拥挤信号因子的破墙复盘

## Observations
- [summary] 一句话版
：我在 EUR/TOP2500/D1 挖一个高拥挤的微观结构信号族（订单失衡/流量类评分，代称 5D_IMB），纯信号方向指标全绿却提交 403，经历 34 批 × 8 ≈
272 次表达式实验
后，靠"跨环混信号补末期"破墙提交首个因子，最终同环收官 3 个因子。这篇想讲的不是"哪个因子能赚"，而是
"为什么高 Sharpe 会被平台闸门拦下，以及怎么系统性地找到唯一交点"

一、核心 Idea：先有"理所当然"，后有"提交失败"

灵感来源不是一篇研报，而是一个研究流程问题：
当你把一个"顺理成章"的信号做到回测全绿，提交却仍然被平台拒掉，问题到底出在哪？

我选的战场是 EUR/TOP2500/D1 上一个
高拥挤的微观结构信号族
（订单失衡/流量类评分字段，代称 5D_IMB）。它在文献里有清晰的经济逻辑——知情交易者的失衡会在短窗口内被价格吸收，之后由流动性提供者补偿——翻译成横截面假设就是"失衡后短期反转/延续，方向由数据定"。做量化的人都懂：
这种逻辑越"理所当然"，生产池里在用的人就越多
。这个字段族在 EUR/TOP2500 的在用 alpha 数量级在 1.1 万以上。

于是整场战役真正的主矛盾浮出水面：
不是"怎么让 Sharpe 更高"，而是"为什么高 Sharpe 过不了平台闸门，以及怎么系统地找到唯一交点"。
下面所有内容都围绕这条主线。


- [code_template] `ts_backfill(score, 120~180)`
- [code_template] `winsorize(..., std=4)`
- [code_template] `ts_scale(..., 504)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
