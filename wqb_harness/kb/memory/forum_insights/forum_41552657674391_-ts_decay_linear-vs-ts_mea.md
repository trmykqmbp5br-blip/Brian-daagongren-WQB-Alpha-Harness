---
title: "[技术讨论] ts_decay_linear vs ts_mean：如何选择合适的时间序列平滑操作"
type: forum_insight
permalink: memory/forum_insights/forum_41552657674391_-ts_decay_linear-vs-ts_mea
item_id: 41552657674391
votes: 0
tags: [forum, concentrated_weight]
---

# [技术讨论] ts_decay_linear vs ts_mean：如何选择合适的时间序列平滑操作

## Observations
- [summary] ts_decay_linear与ts_mean的选择思考

在时间序列操作中，
`ts_mean(x, d)`
和
`ts_decay_linear(x, d)`
都是常用的平滑操作，但它们代表了不同的信号处理哲学。很多顾问习惯性使用
`ts_mean`
，但
`ts_decay_linear`
在某些场景下可能更合适。

两者的核心区别

ts_mean(x, d)
：等权平均

过去d天内每一天的数据权重相同

对历史信号和近期信号同等对待

适合捕捉稳定的、持续的趋势

ts_decay_linear(x, d)
：线性衰减加权

近期数据权重更高，历史数据权重线性衰减

更强调最新信息，对信号变化更敏感

适合捕捉动态演变的信号

选择建议

根据信号特性选择合适的操作：

信号类型

推荐操作

原因

基本面数据（如盈利、营收）

ts_mean

基本面变化慢，历史信息仍有价值

情绪/分析师数据

ts_decay_linear

情绪变化快，近期信息更重要

价格动量

ts_decay_linear

动量信号有时效性，需要快速响应

波动率/风险指标

ts_mean

波动率具有聚集性，历史波动有参考价值

另类数据（如新闻情绪）

ts_decay_linear

另类数据通常时效性强

进阶思考

除了这两个操作符，BRAIN平台还提供了其他衰减选项：

`ts_decay_exp_window(x, d, factor)`
：指数衰减，可以更激进地强调近期信息

`ts_weighted_decay(x, k)`
：可自定义衰减速率

理解不同衰减方式的数学含义和金融直觉，可以帮助我们构建更贴合信号特性的Alpha表达式。选择正确的衰减方式，往往比调整窗口长度更有效。
- [code_template] `ts_mean(x, d)`
- [code_template] `ts_decay_linear(x, d)`
- [code_template] `ts_decay_exp_window(x, d, factor)`
- [code_template] `ts_weighted_decay(x, k)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
