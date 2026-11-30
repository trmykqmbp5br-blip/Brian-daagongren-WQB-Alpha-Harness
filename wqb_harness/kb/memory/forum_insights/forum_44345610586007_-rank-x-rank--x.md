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
：模拟器对做空腿施加成本/可借性约束（暴跌股、跌停附近做空贵或不可成交），多头腿不受限 → 翻转后盈亏结构被成本模型扭曲。已验证
确定性
：同代码+同设置重复模拟逐位复现（alpha id 去重、指标一致），故非随机。

铁律
：🔧 永远直接模拟目标符号，永远不要假设
`-x`
是
`x`
的镜像。符号决策必须用实测 sharpe 定，不能用"翻转即可"推理。

二、H53 期权塔（USA）——证伪：SUB_UNIVERSE 结构性墙

字段勘误：帖主
`opt4_*`
不存在，实为
`opt40_ivcall30/ivput30/ivcall360`
等

call-put IV 差（Ang/Bali/Cakici）证伪：sh 0.37-1.31，换手>1

🔥 IV smirk（Xing/Zhang/Zhao）
`-rank(opt40_ivput30-opt40_ivcall30)`
sh 2.22/L2Y 2.81 但换手 1.0 爆闸

🔥
rank-then-smooth >> smooth-then-rank
：
`-ts_mean(rank(spread),22)`
sh 2.12/fit 1.59/turn 0.14/L2Y 2.51/CLUSTER 1.65 全 PASS，
唯独 LOW_SUB_UNIVERSE_SHARPE FAIL
（0.54 vs 0.92）

16 变体全扫描（窗口 5-44 × tenor 30/60/90 × 4 中性化 × TOP3000/TOP1000 × group_rank）：sub 比值恒 0.28-0.32，
低于本账号 33 条 ACTIVE 观测最小值 0.29
→ 与价值簇 region-lock 同类的结构性墙

MARKET 中性化（sh 1.13-1.33）与 TOP1000（0.68-0.81）均杀死信号

三、H54 regime 条件化（IND）——突破：两个零 FAIL 候选

基础 pwvoKVO6（INST_BUYSELL，PROD 0.676 卡线）改造为：
- [code_template] `rank(x) 与 rank(-x)`
- [code_template] `rank(-ts_delta(close,1))`
- [code_template] `rank(ts_delta(close,1))`
- [code_template] `rank(-x) = 1 - rank(x)`
- [code_template] `rank((minimum_daily_price-low)/close)`
- [code_template] `rank(...)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
