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
rank 只保序。第一名比第二名强 10 倍还是强 1%，rank 之后完全一样。原始信号的"距离"信息全没了。

2）隐含等权。
直接相加等于假设 a、b 预测力相同。但两个信号通常一强一弱，用 zscore 加权或 regression 组合能做得更好。

3）分布变形。
两个 [0,1] 均匀分布相加得到三角分布——中间扎堆、两端稀疏。大部分股票的 alpha 值挤在中间，区分度反而下降。

4）相关性陷阱。
a、b 若高度相关，
`rank(a)+rank(b)`
约等于
`2*rank(a)`
，白花一个字段和一个算子。

我的判断

rank+rank 能不能用，取决于 a、b 是否互补。

a、b
高度相关
→ 纯浪费，该禁

a、b
量纲差异大且信息互补
→ rank 归一化是刚需，这个形式合理

至于"互补"从哪来，我后来越想越觉得是关键：
别在同一数据集里挑字段，要跨数据集挑。
这点我在第四节展开。

现实金融上，rank(a)+rank(b) 对应的是"
多信号序数投票
"——不问每个信号有多强，只问"这只股票在各个信号里分别排第几"，然后把名次加总。这思路本身站得住（换来了对 outlier 和量纲的免疫），代价是丢了强度信息和权重灵活性。

平台实战
：这条 alpha 跑出 Sharpe 1.92 / Fitness 1.10 / Turnover 4.18% / Margin 19.54 bps。它能跑出来不是因为 rank+rank 万能，而是因为
`analyst_consensus`
的两个字段恰好互补、且都是 VECTOR 必须先降维——把 rank 归一化的优点放大了，缺点规避了。

二、数据处理

设置
：USA / TOP3000 / Delay 1，Dataset =
`analyst_consensus`
（标准化分析师一致预期）。

为什么选它
：3424 个字段，绝大多数
`user`
- [code_template] `rank(a) + rank(b)`
- [code_template] `rank(rank(x))`
- [code_template] `rank(a)+rank(b)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
