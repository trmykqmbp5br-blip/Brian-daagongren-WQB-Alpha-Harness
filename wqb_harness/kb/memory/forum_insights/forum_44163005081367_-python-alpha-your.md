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
，t+5416s / 5418s / 5424s / 5454s，报错固定是
`Your simulation has been running too long. If you are running simulations in batch, consider to reduce number of concurrent simulations or input data.`

案例二

两段嵌套
`ts_zscore(ts_backfill(…))`
，最外层
`group_backfill(…, 250)`
作用在
已算好的信号
上

顺利跑完
，784s（冷启动版）、1829s（预热版）

平台会在
5400s 上下
掐断跑太久的仿真：本次被掐的 4 条分别停在 t+5416s / 5418s / 5424s / 5454s，
而
另一条在 t+5423s 刚好跑完
。也就是说 90 分钟附近是一道"差之毫厘"的死亡区——相差几秒就是完赛与出局之别，
没有余量
更刺眼的是：同一个表达式，
FASTEXPR 版 103–230 秒就出结果
，Python 版要 784–1830 秒，
慢 3–18 倍

2. 先做算术，再改代码

Python Alpha 的函数是
逐日被调用
的：
`data.<field>`
- [code_template] `group_backfill(…, 504)`
- [code_template] `ts_zscore(ts_backfill(…))`
- [code_template] `group_backfill(…, 250)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
