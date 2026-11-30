---
title: "IND News 配对实验复盘：算子顺序、截面距离与 Settings 贡献归因"
type: forum_insight
permalink: memory/forum_insights/forum_44844748922263_ind-news-setti
item_id: 44844748922263
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, self_correlation, low_margin]
---

# IND News 配对实验复盘：算子顺序、截面距离与 Settings 贡献归因

## Observations
- [summary] 这轮 IND News 研究，我最想留下的不是一个参数答案，而是几组能改变下一轮实验安排的对照：同一个字段，先合成输入还是先合成状态，截面距离是否保留，缺失值怎么进入信号，以及 settings 的贡献究竟有没有被单独验证。

本文使用 2026 年 11 月 7 日整理的冻结记录。范围为
IND / Delay 1 / TOP500，2014—2023
。展示的核心数值字段为 News85 的
`sentiment_overall_median`
；
`sector`
来自 pv1，仅作为常见 GROUP。表达式里的 sector 分组与模拟设置里的风险中性化是两层处理。

阅读口径：
所有年份，包括 2023，都参与过优化与筛选。下文的通过率仅指模拟质量门，先于相关性和完整原生检查；相关变体不能当成独立试验，也没有独立样本外或实盘证明。

一、先把约束与证据分开

本次用户研究约束是：数值字段来自同一 News dataset，最多 3 个不同数值字段、8 次计费算子（重复调用也计数），
`ts_backfill`
、
`group_backfill`
与常见 GROUP 另行豁免；设置使用风险中性化并保持
`maxTrade=ON`
。这些是本次研究约定，不替代平台当前 PPA、ATOM、主题或标签的全部规则。

筛选目标为 Sharpe>1.58、Fitness>1、Margin>15bp、无 FAIL、SC<0.3、PC<0.7，尽量让换手接近 12%，同时关注 2Y、Robust 与 2023。本文分组统计的质量门为：前述 S/F/Margin、模拟无 FAIL、Robust≥1、2Y≥1.58，
尚未计入 SC/PC 和正式验收

二、非线性算子的顺序，就是假设的一部分

设
`x=ts_backfill(sentiment_overall_median,5)`
，
`m=ts_median(x,w)`
。我比较了两条因果路径：

`A：先形成状态，再合成
m = ts_median(x,w);
z = m + ts_delay(m,lag);

B：先合成输入，再形成状态
z = ts_median(x + ts_delay(x,lag),w);

两者随后使用相同的 group_scale、中心移动、截尾和 signed_power 映射。`

Round17 冻结了 w∈{124,126}、中心∈{0.65,0.7}、lag∈{5,10,21} 的 12 组配对，风险中性化 CROWDING、decay=8、truncation=0.02。A 有
8/12
通过模拟质量门，B 为
0/12
。两者都只用当期与过去数据；差异来自中位数等非线性变换不能随意交换顺序。

可复用的做法是：把“状态”和“观测”分别定义清楚，再做算子换序对照。这里支持这一个字段、窗口和映射下的 A，并不支持“永远先平滑再合成”。

三、group_rank 不是 group_scale 的免费替换

group_scale 保留组内数值的相对距离；group_rank 主要保留顺序。接着再减去中心、做有界截尾和幂变换，得到的是不同的仓位映射，不能因为都叫“组内处理”就认为它们等价。

对照设计

模拟质量门通过

group_scale 有界邻域

40/40

这片邻域值得继续优化

group_rank 替换对照

0/8

替换后丢失的距离信息值得诊断

有界核心的幂次对照

16/16

有效性未局限在单一幂次

固定 CROWDING 的 settings 邻域

40/40

在所测 dec
- [code_template] `ts_backfill(sentiment_overall_median,5)`
- [code_template] `ts_median(x,w)`
- [code_template] `ts_delay(m,lag)`
- [code_template] `ts_median(x + ts_delay(x,lag),w)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
