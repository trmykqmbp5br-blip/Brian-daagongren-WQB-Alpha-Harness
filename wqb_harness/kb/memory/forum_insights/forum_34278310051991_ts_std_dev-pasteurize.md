---
title: "ts_std_dev 与 pasteurize 的区别与应用"
type: forum_insight
permalink: memory/forum_insights/forum_34278310051991_ts_std_dev-pasteurize
item_id: 34278310051991
votes: 0
tags: [forum, general]
---

# ts_std_dev 与 pasteurize 的区别与应用

## Observations
- [summary] 在
Fast Expression
中，
`ts_std_dev(x, d)`
用于计算时间序列
`x`
在最近
`d`
天的标准差，它反映了数据的波动幅度。标准差越高，说明价格或指标的波动越剧烈，风险也通常更大；标准差越低，则说明市场较为平稳。该函数常被用于衡量风险、构建波动相关的 Alpha 信号，或作为监测市场不稳定的工具。不过需要注意，
`ts_std_dev()`
只能描述波动大小，并不能判断上涨或下跌的方向，因此通常需要结合
`delta`
、
`correlation`
、
`ts_rank`
等方向性函数来使用。

与之相比，
`pasteurize(x)`
的作用并不是计算波动，而是对序列进行“杀菌”式的预处理，自动清洗极端异常点，使数据更平滑、更稳定，而无需像
`nan_out()`
那样手动设定上下阈值。换句话说，
`ts_std_dev()`
关注的是“测量市场温度”，而
`pasteurize()`
则专注于“净化原料”。在实际应用中，两者往往可以配合使用：先通过
`pasteurize()`
去除噪声和极端点，再利用
`ts_std_dev()`
计算真实的波动水平，从而得到更可靠的交易信号。
- [code_template] `ts_std_dev(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
