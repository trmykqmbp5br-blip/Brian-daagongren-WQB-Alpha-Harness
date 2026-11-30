---
title: "【Alpha灵感】Template：Delta反转"
type: forum_insight
permalink: memory/forum_insights/forum_25273502605847_-alpha-template-delta
item_id: 25273502605847
votes: 0
tags: [forum, low_fitness]
---

# 【Alpha灵感】Template：Delta反转

## Observations
- [summary] -ts_delta(close, 3)
是一个经典的反转因子，主要用于捕捉股票价格的短期反转效应。核心逻辑是，短期内股票价格存在回归到均值的倾向。如果一只股票在过去3天内价格上涨较多，市场可能会调整这一价格，导致股价回落；相反，如果价格下跌，可能会出现反弹。因子构建中加入了负号，意味着我们关注的是在价格上涨的股票中做空，在价格下跌的股票中做多。这反映了对短期反转的预期：上涨的股票可能会出现回调，下跌的股票可能会出现反弹。该alpha在GLB有信号，但不足以提交（fitness过低）。

从中我们可以抽象出一个Template：- ts_delta(A, 3)，用于挖掘反转因子（时间参数可以根据dataset/datafield调整）。通过遍历pv1, model77两个dataset共计12+536=548个datafield，筛选只显示sharp>2的alpha，发现有10个alpha直接可提交（下图绿色代表可提交；prod-correlation也可以通过）。

例如：

1.

2.

3.
- [code_template] `ts_delta(close, 3)`
- [code_template] `ts_delta(A, 3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
