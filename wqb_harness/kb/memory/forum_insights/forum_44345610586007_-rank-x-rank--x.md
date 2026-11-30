---
title: "【平台机制基准】rank(x) 与 rank(-x) 不镜像——翻转不对称性实测 + H53-H56 候选轮四项结论"
type: forum_insight
permalink: memory/forum_insights/forum_44345610586007_-rank-x-rank--x
item_id: 44345610586007
votes: 0
tags: [forum, high_turnover, low_sharpe, low_sub_universe_sharpe]
---

# 【平台机制基准】rank(x) 与 rank(-x) 不镜像——翻转不对称性实测 + H53-H56 候选轮四项结论

## Observations
- [summary] 【平台机制基准】rank(x) 与 rank(-x) 不镜像——翻转不对称性实测 + H53-H56 候选轮四项结论

第 12 轮候选轮跑了 80 次模拟，四项假设全部结案。其中最反直觉、也最容易踩坑的发现是
平台存在"翻转不对称性"
：数学上互为镜像的两个表达式，实测绩效差几个 sharpe。先讲这个，再附四项候选结论。

一、🔥🔥 翻转不对称性：rank(x) 与 rank(-x) 不等价（平台通用属性）

纯收益对照（CHN/TOP2000U/D1/SUBIND，全同设置）：

表达式

sharpe

turnover

`rank(-ts_delta(close,1))`
（买输家）

-0.46

1.2857

`rank(ts_delta(close,1))`
（买赢家）

-5.80

1.2931

二者换手几乎相同（差值 0.007），但 sharpe 差了
5.3
。按定义
`rank(-x) = 1 - rank(x)`
，中性化后仅差一个常数，应当精确镜像——实测不是。限价接近度族同理：
`rank((minimum_daily_price-low)/close)`
=
-3.82
，而
`-rank(...)`
= -2.2（不是 +3.82）。

推测机制
：模拟器对做空腿施加成本/可借性约束（暴跌股、跌停附近做空贵或不可成交），多头腿不受限 → 
- [code_template] `rank(x) 与 rank(-x)`
- [code_template] `rank(-ts_delta(close,1))`
- [code_template] `rank(ts_delta(close,1))`
- [code_template] `rank(-x) = 1 - rank(x)`
- [code_template] `rank((minimum_daily_price-low)/close)`
- [code_template] `rank(...)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
