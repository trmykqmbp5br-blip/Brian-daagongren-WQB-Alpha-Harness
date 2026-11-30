---
title: "ts_count_nans(x, d)介紹"
type: forum_insight
permalink: memory/forum_insights/forum_39034095676183_ts_count_nans-x-d
item_id: 39034095676183
votes: 0
tags: [forum, general]
---

# ts_count_nans(x, d)介紹

## Observations
- [summary] 算子定義與核心邏輯

全稱
：Time-Series Count NaNs

功能
：計算指定數據序列
x
在過去
d
天內出現缺失值（NaN）的總次數。

分類
：組合算子 (Combo)、常規算子 (Regular)

數學表達
：

ts_count_nans
(
x
,
d
)
=
i
=
0
∑
- [code_template] `ts_count_nans(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
