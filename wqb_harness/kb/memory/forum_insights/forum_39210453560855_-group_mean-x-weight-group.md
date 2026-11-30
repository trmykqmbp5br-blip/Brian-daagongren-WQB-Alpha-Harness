---
title: "深入解析 group_mean(x, weight, group) 運算子"
type: forum_insight
permalink: memory/forum_insights/forum_39210453560855_-group_mean-x-weight-group
item_id: 39210453560855
votes: 0
tags: [forum, concentrated_weight]
---

# 深入解析 group_mean(x, weight, group) 運算子

## Observations
- [summary] `group_mean`
是一個專門用於計算**調和平均數（Harmonic Mean）**的群組運算子。與一般的算術平均數（Arithmetic Mean）不同，調和平均數在處理「比率（Ratios）」或「倍數（Multiples）」類型的數據（如 P/E Ratio、P/S Ratio）時，能提供更具代表性且不被極端值扭曲的統計結果。

技術原理與數學公式

`group_mean`
在每個指定的
`group`
內，根據權重
`weight`
計算
x
的調和平均數。

其數學表達式如下：

H
=
∑
x
i
​
w
i
​
​
∑
- [code_template] `group_mean(x, weight, group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
