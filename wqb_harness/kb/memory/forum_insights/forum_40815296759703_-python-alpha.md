---
title: "[Python Alpha 挑战赛] 从数据定义到硬核推土机：手搓 ECDF 与高斯映射，深挖“最悲观预期”长牛动量"
type: forum_insight
permalink: memory/forum_insights/forum_40815296759703_-python-alpha
item_id: 40815296759703
votes: 0
tags: [forum, general]
---

# [Python Alpha 挑战赛] 从数据定义到硬核推土机：手搓 ECDF 与高斯映射，深挖“最悲观预期”长牛动量

## Observations
- [summary] 1, Idea：

起因与发现：
最近在翻 Data 淘金，重点盯上了
`anl4_qfv4_eps_low`
这个冷门字段。看了一下官方的具体字段含义，它代表的是
分析师对远期（Forward）EPS 给出的最低预期值

这个金融逻辑其实非常性感：市场上的一致预期（均值/中位数）往往非常拥挤且滞后，但我只盯“最悲观的那个声音”。当全市场砸盘砸得最狠、给出最低预测的分析师，都开始默默上调远期 EPS 时，这往往意味着基本面真正意义上的“利空出尽”，是绝佳的长牛反转信号。

为了看清底细，我专门去
Lab
里拉了一下这个字段的真实数据状态。从覆盖率来看，它的时序连续性其实非常好（如下图所示），并不是那种零星残缺的数据。

但盯着它的分布图（Distribution），我发现了两个致命的硬伤：

绝对值尺度无法横向对比
：EPS 是个绝对面值，百元股和几毛钱的股票，其 EPS 的绝对变化量根本不在一个量级。如果直接算 Delta，整个因子的信号会被高价股彻底绑架。

分布偏斜与高密度的“平局粘性”
：最悲观的预测往往有很强的粘性，数据里存在大量连续多日完全相同的数值（Ties），且整体分布呈现显著的非正态长尾特征。

Fast Expression 的局限：
如果用老平台的表达式，直接用
`ts_delta`
做差分，出来的信号全是毛刺，完全没法用。如果加一层
`ts_quantile(..., 180)`
来做分位数平滑，又会遇到一个黑盒坑：分析师预期这玩意儿“平局（Tie）”太多了，经常连续几个月数值趴着不动，底层 R
- [code_template] `ts_quantile(..., 180)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
