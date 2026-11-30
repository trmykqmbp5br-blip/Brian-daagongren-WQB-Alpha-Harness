---
title: "【Alpha Idea】rank + rank：AI 最爱造、大佬却明令禁止的写法，到底能不能用？"
type: forum_insight
permalink: memory/forum_insights/forum_43244714809367_-alpha-idea-rank-rank-ai
item_id: 43244714809367
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation, low_margin]
---

# 【Alpha Idea】rank + rank：AI 最爱造、大佬却明令禁止的写法，到底能不能用？

## Observations
- [summary] 一、核心 Idea

先把范围说清楚
：本文讨论的 rank+rank 是
`rank(a) + rank(b)`
—— 两个信号各自做完截面归一化后直接相加。
不是

`rank(rank(x))`
那种嵌套（那个纯冗余，不在讨论范围内）。

灵感来源

这个想法的起点不是研报也不是市场洞察，而是我用 AI 辅助挖因子时撞上的一个矛盾。

AI 特别爱造这个形式。
你让它给个 alpha，它很自然地就写出
`rank(a) + rank(b)`
。不是偶发，是高频、稳定地偏爱。

但论坛大佬们分享的 prompt 里，几乎都禁 AI 用 rank+rank。

而顾问课上 junfeng 大佬讲过，rank + rank 这个思路是拿过诺贝尔经济学奖的。

三个信息打架，所以我想把它拆开看看：为什么 AI 偏爱、为什么老手要禁、这东西到底能不能真的产生效果。

AI 为什么偏爱

LLM 学的是文本模式，不是金融逻辑。

`rank(a) + rank(b)`
是 alpha 语料里最高频的模板之一，而且它"看起来永远安全"——量纲自动统一、天然抑制 outlier、输出锁在 [0,1]。

模型做 token 预测时倾向吐这个，是统计惯性，不是推理结果。

老手为什么要禁

我自己拆出四个理由：

1）丢强度。
rank 只保序。第一名比第二名强 10 倍还是强 1%，rank
- [code_template] `rank(a) + rank(b)`
- [code_template] `rank(rank(x))`
- [code_template] `rank(a)+rank(b)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
