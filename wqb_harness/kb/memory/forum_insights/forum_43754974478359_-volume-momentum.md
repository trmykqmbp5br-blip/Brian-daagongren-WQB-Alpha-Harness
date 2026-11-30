---
title: "量化小知识｜成交量动量 Volume Momentum 考点"
type: forum_insight
permalink: memory/forum_insights/forum_43754974478359_-volume-momentum
item_id: 43754974478359
votes: 0
tags: [forum, general]
---

# 量化小知识｜成交量动量 Volume Momentum 考点

## Observations
- [summary] 题目：Which of these Alpha expressions captures a volume momentum idea? 选项：

sqrt(rank(ts_mean(volume, 5) / ts_mean(volume, 240)))

sqrt(rank(ts_mean(volume, 240) / ts_mean(volume, 5)))

-log(volume) * 15

sigmoid(volume) / 252

✅
正确答案：sqrt (rank (ts_mean (volume, 5) /ts_mean (volume, 240)))

知识点讲解

核心概念：Volume Momentum 成交量动量

成交量动量逻辑：
近期成交量相比长期平均成交量放大 → 放量，代表资金关注度提升，属于成交量动量信号

`ts_mean(volume,5)`
：近 5 日成交量均值（短期）

`ts_mean(volume,240)`
：近 240 日成交量均值（长期基准）

比值含义：
短期成交量 / 长期成交量
比值越大，代表近期放量越明显，就是成交量动量。

逐个拆解选项

`sqrt(rank(ts_mean(volume, 5) / ts_mean(volume, 240)))`
✅ 正确 短期均量 ÷ 长期均量。比值高 = 最近放量。rank 做截面排序，sqrt 做压缩，是典型成交量动量 Alpha 表达式。

`sqrt(rank(ts_mean(volume, 240) / ts_mean(volume, 5)))`
❌ 长期均量 ÷ 短期均量。比值高代表
近期缩量
，是反向信号，不是量动量。

`-log(volume) * 15`
❌ 单纯对成交量取对数再加负号，只是对成交量本身做变换，没有对比短期 / 长期，不存在动量思想。

`sigmoid(volume) / 252`
❌ sigmoid 把成交量压缩到 0~1 区间，仅做归一化，没有时序对比，无法表达放量 / 缩量动量。

一句话总结

成交量动量核心：
比较短期成交量相对长期成交量是否放大
。短期均量除以长期均量，比值越高代表放量越强。
- [code_template] `rank(ts_mean(volume, 5) / ts_mean(volume, 240)))`
- [code_template] `rank(ts_mean(volume, 240) / ts_mean(volume, 5)))`
- [code_template] `rank (ts_mean (volume, 5) /ts_mean (volume, 240)))`
- [code_template] `ts_mean(volume,5)`
- [code_template] `ts_mean(volume,240)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
