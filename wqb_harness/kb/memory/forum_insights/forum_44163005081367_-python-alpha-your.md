---
title: "【经验分享】大时间窗口 Python Alpha 撞上「Your simulation has been running too long」：一次实测复盘"
type: forum_insight
permalink: memory/forum_insights/forum_44163005081367_-python-alpha-your
item_id: 44163005081367
votes: 0
tags: [forum, general]
---

# 【经验分享】大时间窗口 Python Alpha 撞上「Your simulation has been running too long」：一次实测复盘

## Observations
- [summary] 大时间窗口 Python Alpha 撞上「Your simulation has been running too long」：一次实测复盘

本文介绍「Your simulation has been running too long」问题的一次实测复盘。

首先感谢 CZ80832 大佬的分享：
Python Alpha 实战踩坑与经验总结：从「秒 FAIL」「跑超时」到稳定增量计算

很大程度上和我自己的经验相互印证，因此今天成功地把之前要跑
1.5 小时以上
的大时间窗口 Python Alpha（几乎必撞 Your simulation has been running too long）缩短到了
30 分钟
左右。

0. 一句话结论

超时最可能的主因不是"窗口太大"，而是"每步要搬运、要重算的状态太多"。

把「每步的 store 状态量」当成第一指标来设计，超时问题就变成一道算术题；
把「窗口天数」当成第一指标来优化，就会在 252 / 126 之间反复试探而始终贴着墙跑。

1. 症状

同一账号、同一时段，两条 Python Alpha 的处境完全相反：

案例

结构特征

结果

案例一

三段腿，其中
`group_backfill(…, 504)`
作用在
原始字段
上，三条腿各一个

4 条回测全部被掐
，t+5416s / 5418s / 542
- [code_template] `group_backfill(…, 504)`
- [code_template] `ts_zscore(ts_backfill(…))`
- [code_template] `group_backfill(…, 250)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
