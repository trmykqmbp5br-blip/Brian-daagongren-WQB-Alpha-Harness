---
title: "我把 WorldQuant BRAIN 跑成了一条流水线：数据集 → 算子 → 回测 → 提升"
type: forum_insight
permalink: memory/forum_insights/forum_43843996221335_-worldquant-brain
item_id: 43843996221335
votes: 0
tags: [forum, high_turnover, low_sub_universe_sharpe, self_correlation]
---

# 我把 WorldQuant BRAIN 跑成了一条流水线：数据集 → 算子 → 回测 → 提升

## Observations
- [summary] 一、为什么写这篇

很多人卡在 BRAIN 不是因为不会写表达式，而是把挖矿当成了"灵感→回测→碰运气"的随机事件。我在知识库里反复翻官方文档和论坛老帖后，最大的体会是：
Alpha 研究是可工程化的流水线，而不是玄学
。一条能长期产出的 Loop，核心是「让每一步都可复盘、可回滚、可批量」。

二、Alpha 研究的三个固定阶段（别跳过）

WQ Genius Learn 里反复强调，无论你做价值、动量还是情绪，研究周期永远只有三步，变的是数据和方法，不变的是框架：

提出一个直观的 Alpha 理念
（idea）—— 比如"现金流符号组合能刻画企业生命周期"；

用数据集 + 运算符把它实现
（implementation）—— 选对 region/universe、字段类型、算子；

优化参数与中性化设置，以最佳形式提交
（optimization）—— decay、neutralization、test period 的微调。

成为顾问后可提交四类 Alpha：
PowerPool / ATOMs / Regular / SuperAlpha
，难度与体量递增。新手建议从 PowerPool（更小、更高质量、相关性门槛更低）或 Single Dataset Alpha 起步，别一上来就堆复杂组合。

三、我的挖矿流水线（数据集 → 算子 → 回测 → 提升）

参考知识库
- [code_template] `ts_decay_linear(x,d)`
- [code_template] `ts_mean(x,d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
