---
title: "【操作符深度解析】ts_kth_element：用分位数替代极值，让 signal 不被一两个 outlier 绑架"
type: forum_insight
permalink: memory/forum_insights/forum_41720542593687_-ts_kth_element
item_id: 41720542593687
votes: 0
tags: [forum, general]
---

# 【操作符深度解析】ts_kth_element：用分位数替代极值，让 signal 不被一两个 outlier 绑架

## Observations
- [summary] 用
`ts_max(x, 20)`
找过去 20 天的最高点有一个隐患：如果这 20 天里有一天出现了极端暴涨（比如财报日 +15%），之后整整 20 天里 ts_max 返回的永远是那个 outlier——整个信号被一天绑架了。
`ts_kth_element(x, d, k)`
是 ts_max 和 ts_min 的精细化替代品。它返回的是过去 d 天里
第 k 大
的值，而不是最大值。k=1 等价于 max，k=d 等价于 min，k=d/2 等价于中位数。
实用场景：如果 k=2 或 k=3（跳过最大 1-2 个 day），等于在内置了一层"时间去噪"——那个财报日 +15% 只是 k=1，k=2 拿去的是次高点，你的信号不会被它持续影响 20 天。
和 ts_quantile(x, d, p) 的区别
ts_quantile 是按分位数取（如 p=0.9 取前 10% 的分位值），ts_kth_element 是按绝对排名取（k=3 就是第 3 高，不管 20 天里有几个 outlier）。如果你的 d 比较小（比如 5 到 10 天），kth_element 比 quantile 更直观——k=3 就是"跳过最高的两天"；但 d 很大（60+ 天）时，quantile(p=0.95) 比 k=3 更合理，因为 60 天里跳过 3 个极端的影响可以忽略不计。
三个操作建议

做动量信号时把 ts_max 换
`ts_kth_element(x, 20, k=2)`
，避免单日暴涨污染整个 rolling 窗口

做反转信号时把 ts_min 换成
`ts_kth_element(x, 20, k=18)`
——相当于跳过最低的两个 day

用在 volume 上做量价背离时，取
`ts_kth_element(volume, 60, k=5)`
，跳过那几次"天量"（如成分股调整日），看到的是日常真实成交量水平
- [code_template] `ts_max(x, 20)`
- [code_template] `ts_kth_element(x, d, k)`
- [code_template] `ts_quantile(x, d, p)`
- [code_template] `quantile(p=0.95)`
- [code_template] `ts_kth_element(x, 20, k=2)`
- [code_template] `ts_kth_element(x, 20, k=18)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
