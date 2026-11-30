---
title: "关于ts_backfill算子官方解释的疑问"
type: forum_insight
permalink: memory/forum_insights/forum_42693512776215_-ts_backfill
item_id: 42693512776215
votes: 0
tags: [forum, general]
---

# 关于ts_backfill算子官方解释的疑问

## Observations
- [summary] 下图所示为官方文档中关于算子ts_backfill的举例解释。让我困惑的是图中最后三行

Using ts_backfill(volume, 3, k=2) on Day 5:

Looks for the 2nd most recent non-NaN value within 3 days.

Finds 100 on Day 1, so Day 5's value becomes 100.

为什么Day5往前回看三日取第二个非NaN值会取到Day1的值呢？

Day5回看的三日应该是Day2、Day3、Day4三天吧。我没太明白怎么取到的Day1。

这个是文档错误  还是  我对这个算子的理解错误
- [code_template] `ts_backfill(volume, 3, k=2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
