---
title: "Decay不是调个数字就完事了：关于decay调优我踩过最深的三个坑"
type: forum_insight
permalink: memory/forum_insights/forum_42132426643863_decay-decay
item_id: 42132426643863
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# Decay不是调个数字就完事了：关于decay调优我踩过最深的三个坑

## Observations
- [summary] 大家好，今天想分享一个我在调参过程中反复踩坑才搞明白的问题——decay 到底应该怎么调。

刚开始做 alpha 的时候，我对 decay 的理解就是一个"填个数字试试"的参数。Sharpe 不够高就加 decay，turnover 太高就减 decay。直到后来连着翻车了几十个 alpha，才开始认真琢磨这件事的底层逻辑。

第一个坑：decay 的目标不是拉高 Sharpe，是稳定信号衰减速度

我早期犯的最大错误就是盯着 Sharpe 调 decay。举个例子：

`ts_decay_linear(ts_rank(return, 5), 20)`

decay=20 的时候 Sharpe 是 1.45，decay=8 的时候 Sharpe 只有 1.28。看起来 20 更好对吧？问题来了——OS 上 decay=20 的 Sharpe 直接掉到了 0.6，而 decay=8 的 OS Sharpe 还有 1.1。

后来我终于想明白了：

decay 的真实作用不是"增强信号"，是控制"信号权重衰减的速度"

decay 越大，越远的历史数据权重越高 → 信号越"钝"，越接近长期均值，IS 看起来稳但 OS 跑不远

decay 越小，越近的数据权重越高 → 信号越"敏"，越接近即时变化，IS 波动大但 OS 更真实

判断标准应该从"IS Sharpe 是不是最高"变成：
"decay 取不同值时，信号方向是否稳定，Sharpe 波动是否在合理范围内"
。如果 decay=5 和 decay=20 的信号方向正负都反了，那你调的就不是 decay，是在拟合噪声。

第二个坑：decay 和 turnover 不是独立的，和 neutralization 一起构成三角平衡

我之前踩过的典型场景：

跑出一个 alpha，Sharpe 1.4，turnover 0.55 → 觉得 turnover 太高

把 decay 从 5 调到 15 → turnover 降到 0.35 → 开心

提交 → 被拒，原因：IS Sharpe 降了但 OS 崩得更厉害

原因是什么？增加 decay 的确拉长了持仓周期、降低了 turnover，但同时也把信号"磨平"了——原本捕捉的是 5 日级别的短周期反转，decay 拉到 15 后变成了模糊的长期均值，本质上已经不是同一个 alpha 了。

正确的做法是：

如果你想降低 turnover
，首选不是调 decay，而是缩小 universe 范围、加严格一点的 truncation、或者收紧 bucket 的分位

decay 的值应该由信号本身的周期决定
——短周期反转用 decay 2-8，中周期动量用 decay 10-20，长期价值用 decay 20+

当 decay 和 neutralization 同时改动时
，交互效应非常强，一定分开测试

我现在的工作流程是：先确定信号周期的性质 → 给一个对应的 decay 范围 → 在这个范围内用多个值跑，检查 Sharpe/self_corr 曲线的稳定性 → 取曲线最平稳的区间中段值。

第三个坑：同一个 decay 在不同的 neutralization 下含义完全不同

这是我花时间最多的一个坑。拿一个简单的 reversal 模板说：

`ts_av_diff(close, 5)`

不同 neutralization 下，decay=5 的实际效果差异巨大：

无 neutralization
：decay=5，信号重点在最近 5 天，权重衰减快。如果昨天涨停、今天跌停，信号权重分配正常

SUBINDUSTRY neutralization
：decay=5 的"5"代表的不是绝对天数，而是
行业内排名变化的衰减速度
- [code_template] `ts_decay_linear(ts_rank(return, 5), 20)`
- [code_template] `ts_av_diff(close, 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
