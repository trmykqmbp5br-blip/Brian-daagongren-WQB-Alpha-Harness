---
title: "【Super Alpha 实战】Combination 表达式拆解——1-maxCorr 自相关加权，为什么能让 Super 压住自相关检查"
type: forum_insight
permalink: memory/forum_insights/forum_42738863064215_-super-alpha-combination
item_id: 42738863064215
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation]
---

# 【Super Alpha 实战】Combination 表达式拆解——1-maxCorr 自相关加权，为什么能让 Super 压住自相关检查

## Observations
- [summary] 大家好，最近在调 Super Alpha，把 Combination 表达式逐行拆开，聊聊我为什么用它，以及它背后的"减分加权"逻辑。
一、完整表达式
`stats = generate_stats(alpha);
innerCorr = self_corr(stats.returns, 500);
ic = if_else(innerCorr == 1.0, nan, innerCorr);
maxCorr = reduce_max(ic);
1 - maxCorr`
二、逐行拆解：这不是"加权平均"，是"减分制"

`generate_stats(alpha)`
：对每个组件 alpha 生成收益统计，拿到它的日收益序列。

`self_corr(stats.returns, 500)`
：算收益序列在 500 天窗口上的自相关。这里的关键词是
自相关
——它衡量的是"今天的收益和昨天的收益像不像"，而不是"和别的 alpha 像不像"。

`if_else(innerCorr == 1.0, nan, innerCorr)`
：把完美自相关 1.0（也就是序列和自身的零滞后项）置为 NaN 剔除，避免"自己和自己比"的假高分污染结果。

`reduce_max(ic)`
：取剩余自相关里的最大值，作为这个 alpha 的"自相关惩罚项"。

`1 - maxCorr`
：
最终权重 = 1 减去最大自相关

三、这套公式到底在奖励什么？
一句话：
它奖励"日收益彼此独立"的组件，惩罚"每天信号黏糊糊重复"的组件。
如果一个 alpha 的日收益自相关高，说明它今天在涨、明天大概率还在涨（信号钝化、换手慢、反应滞后），这种 alpha 叠进 Super 会让整个组合的收益序列也黏在一起，Super 级别的自相关检查（SELF_CORRELATION）就危险了。
反过来，日收益自相关低的 alpha，意味着它的信号每天都在"独立刷新"，叠进组合后能给组合带来真正的新信息。
`1 - maxCorr`
就是把这个逻辑量化成权重：
自相关越低，权重越接近 1；自相关越高，权重被压得越狠。
四、为什么我最后落在这一版
我的 Super 组件池里既有快反转类、也有慢信息类（分析师修正类）信号，两类 alpha 的自相关天然不同。用等权或者按 Sharpe 加权，都容易让慢信号把组合节奏拖慢、自相关抬头；而
`1 - maxCorr`
会自动给低自相关的组件更高权重，等于是
让组合"自动去钝化"
实测这套组合在 MEA 上 IS Sharpe 5.39、Fitness 6.59，investability 约束下 Sharpe 2.95，自相关检查也稳住了。
五、可替换的变体思路

想惩罚更强，可以把
`1 - maxCorr`
换成
`1 - maxCorr^2`
（平方后惩罚更陡）。

想只盯"最高峰"以外的整体水平，可以用
`reduce_mean(ic)`
替代
`reduce_max(ic)`

窗口 500 可以按你的持仓周期调：偏短线的可以缩到 250，偏长线的放到 750 试试。

抛个问题给大家
：你们的 Combination 是走"自相关减分"路线，还是"Sharpe/IC 加权"路线？有没有人试过把
`prod_corr`
直接写进组合公式？评论区交流一下。
- [code_template] `if_else(innerCorr == 1.0, nan, innerCorr)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
