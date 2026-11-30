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

筛选目标为 Sharpe>1.58、Fitness>1、Mar
- [code_template] `ts_backfill(sentiment_overall_median,5)`
- [code_template] `ts_median(x,w)`
- [code_template] `ts_delay(m,lag)`
- [code_template] `ts_median(x + ts_delay(x,lag),w)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
