---
title: "ts_quantile、ts_zscore、ts_rank、ts_scale 到底该怎么选？"
type: forum_insight
permalink: memory/forum_insights/forum_45143956681879_ts_quantile-ts_zscore-ts_rank-ts
item_id: 45143956681879
votes: 0
tags: [forum, general]
---

# ts_quantile、ts_zscore、ts_rank、ts_scale 到底该怎么选？

## Observations
- [summary] 我们经常需要对原始数据进行标准化处理。
`ts_quantile`
、
`ts_zscore`
、
`ts_rank`
和
`ts_scale`
都可以用于时间序列变换，但它们保留的信息不同，因此适用场景也不同。
简单来说：

ts_rank
：关注当前值在历史数据中的相对排名。

ts_zscore
：关注当前值偏离历史均值多少个标准差。

ts_scale
：关注当前值处于历史最大值与最小值之间的什么位置。

ts_quantile
：先计算历史排名，再通过指定分布的逆累积分布函数进行映射。

二、什么情况下使用 ts_rank？
表达式：
`ts_rank(x, 120)`
它衡量当前值在过去 120 天中的相对排名。
例如，某只股票当前成交量处于过去 120 天的第 95 百分位，那么结果大约为 0.95。
适合的场景：

数据存在较多极端值，希望降低异常值影响。

更关心历史相对位置，而不是绝对变化幅度。

构建动量、趋势强弱或相对估值因子。

示例：
`ts_rank(volume, 120)`
用于衡量当前成交量相对于历史水平的高低。
优点：
对极端值相对稳健，不依赖原始数据的具体量纲。
缺点：
丢失幅度信息。例如，历史最高值比第二高值大 1% 或 100%，排名可能没有明显区别。
三、什么情况下使用 ts_zscore？
表达式：
`ts_zscore(x, 120)`
它衡量当前值与过去 120 天均值的距离，并以标准差为单位表示。
例如：

Z-score = 2：当前值比历史均值高 2 个标准差。

Z-score = -2：当前值比历史均值低 2 个标准差。

Z-score = 0：当前值等于历史均值。

适合的场景：

构建均值回归 Alpha。

检测价格、成交量或基本面数据的异常变化。

希望保留信号偏离历史正常水平的强度。
- [code_template] `ts_rank(x, 120)`
- [code_template] `ts_rank(volume, 120)`
- [code_template] `ts_zscore(x, 120)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
