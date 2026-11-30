---
title: "【Alpha模板】group_zscore截面标准化：捕捉行业相对信号"
type: forum_insight
permalink: memory/forum_insights/forum_42047836076055_-alpha-group_zscore
item_id: 42047836076055
votes: 0
tags: [forum, low_sharpe, low_margin]
---

# 【Alpha模板】group_zscore截面标准化：捕捉行业相对信号

## Observations
- [summary] 一、前言

最近在整理自己提交的alpha，发现group_zscore这个算子出场率挺高的，索性总结下这个模板的用法。这篇帖子主要分享group_zscore截面标准化模板的核心逻辑、典型结构和实际效果。

先看下用这个模板跑出来的部分alpha：

交的比较早，margin没有控制好

二、模板核心逻辑

2.1 什么是group_zscore

group_zscore(A, group) 的计算逻辑是：

group_zscore(A, group) = (A - group_mean(A, group)) / group_std(A, group)

简单说就是把字段A在指定分组内做标准化，让每个股票的值表示"在行业内偏离均值多少个标准差"。

和group_neutralize的区别：

- group_neutralize：减去组均值，消除组效应，结果均值为0
- group_zscore：不仅减去均值，还除以标准差，结果均值为0且标准差为1

2.2 为什么要用group_zscore

两个核心优势：

1. 消除行业规模差异：不同行业的公司规模、估值水平天然不同，直接比较会有偏差。group_zscore把每个公司放到行业内比较，更公平。

2. 标准化后更易组合：zscore后数值在-3到3之间（大部分情况），方便和其他信号组合，不会因为某个字段数值范围大就主导结果。

2.3 经济学含义

group_zscore捕捉的是"行业相对信号"：

- 正值：在行业内相对较强
- 负值：在行业内相对较弱
- 绝对值越大：偏离行业平均水平越多

比如用group_zscore(pe_ratio, industry)：
- 高值意味着市盈率在行业内偏高，可能被高估
- 低值意味着市盈率在行业内偏低，可能被低估

三、典型模板结构

3.1 基础结构：单字段截面标准化

最简单的用法：

group_zscore(field, industry)

适用场景：需要捕捉行业内相对强度的信号

示例alpha：qMb5Kge1
- 表达式：-group_zscore(ts_av_diff(rank(ts_zscore(fnd17_ev2rev_cur,120)),5), industry)
- Sharpe: 3.31
- 逻辑：EV/Revenue在行业内的相对位置变化

3.2 进阶结构：双重标准化

先用ts_zscore做时序标准化，再用group_zscore做截面标准化：

group_zscore(ts_zscore(field, period), industry)

这种双重标准化结构，既有时间维度的信息，又有截面维度的比较。

示例alpha：vRVZRGwA
- 表达式：ts_scale(winsorize(group_zscore(subtract(group_zscore(ts_backfill(oth335_combined_all_region_mind + oth335_combined_all_region_hedge, 252), sector), group_zscore(ts_backfill(oth335_combined_all_region_mind, 252), sector)), sector), sector)
- Sharpe: 3.67
- 逻辑：情感信号的双重行业标准化

3.3 组合结构：信号增强

group_zscore可以和其他操作符组合，增强信号：

signed_power(group_zscore(field, industry), power)

幂变换可以放大强信号、压缩弱信号。

示例alpha：N1oNjO18
- 表达式：group_backfill(group_zscore(signed_power(wi
- [code_template] `group_zscore(A, group)`
- [code_template] `group_zscore(A, group) = (A - group_mean(A, group)) / group_std(A, group)`
- [code_template] `group_zscore(field, industry)`
- [code_template] `group_zscore(ts_av_diff(rank(ts_zscore(fnd17_ev2rev_cur,120)),5), industry)`
- [code_template] `group_zscore(ts_zscore(field, period), industry)`
- [code_template] `ts_scale(winsorize(group_zscore(subtract(group_zscore(ts_backfill(oth335_combined_all_region_mind + oth335_combined_all_region_hedge, 252), sector)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
