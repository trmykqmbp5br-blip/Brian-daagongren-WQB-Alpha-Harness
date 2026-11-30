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

二、数据处理：一个 coverage 0.55 的字段，怎么"喂"给横截面

Region / Universe / Delay
：EUR / TOP2500 / D1。同结构换 TOP1200 拥挤度骤降（在用量从 1.1 万级降到数百），但信号强度不足——覆盖差异是数据处理的第一个暗礁。

关键字段
：5D_IMB 评分族（水平评分 + 时序变化两类），辅以 model/analyst 类长窗字段作第二腿。字段
历史覆盖率约 0.55
，大量股票长期缺失。

处理链
（每一步都有实测依据）：

深 backfill 补覆盖
：
`ts_backfill(score, 120~180)`
。coverage 0.55 的字段必须深回填，否则 LOW_SUB_UNIVERSE 闸门必挂——backfill 180 是 LADDER 从 1.2 提升到 2.06 的一半贡献。

组内化
：industry 组内排名，消除行业暴露。

去噪/标准化
：第二腿走
`winsorize(..., std=4)`
+
`ts_scale(..., 504)`
超长窗缩放。

对齐与"停更"排查
：
`days_from_last_change`
门控测试证明字段
没有停更
（门控版与未门控版指标完全相同）——排除了"数据缺失"假说，把诊断焦点锁定到"信号在末期年份失效"。

三、实现方式：12 条死路 + 1 个交点

Setting 基线
：SUBINDUSTRY 中性化 / truncation 0.08 / pasteurization ON / nanHandling OFF / decay 可调。混信号加法统一用
`subtract(A, reverse(B))`
表达 A+B（第二腿必须 reverse，否则两腿抵消，实测 -0.78）。

纯 5D_IMB 方向的典型表现
：回测很美——某结构 Sharpe 2.59 / Fitness 1.78 / turnover 11.2% / margin 10.5bp / PROD 0.6938 / self-corr 0.34 / effective=2，指标几乎
- [code_template] `ts_backfill(score, 120~180)`
- [code_template] `winsorize(..., std=4)`
- [code_template] `ts_scale(..., 504)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
