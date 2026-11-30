---
title: "如何使用trade_when(x, y, z)这个运算符？"
type: forum_insight
permalink: memory/forum_insights/forum_33120494662423_-trade_when-x-y-z
item_id: 33120494662423
votes: 0
tags: [forum, general]
---

# 如何使用trade_when(x, y, z)这个运算符？

## Observations
- [summary] 在WorldQuant Brain平台上，
`trade_when(x, y, z)`
是一个条件交易操作函数，用于在满足特定条件时执行交易。以下是其基本用法和解释：

函数说明：

`trade_when(x, y, z)`

x
：交易条件（布尔值或布尔表达式）。当
`x`
为
`True`
时，执行交易操作。

y
：条件为真时的交易行为（例如
`buy()`
或
`sell()`
）。

z
：条件为假时的交易行为（可选，通常为
`None`
或
`hold()`
）。

使用示例：

基本用法
：

`# 当alpha信号大于0时买入，否则不操作
trade_when(alpha > 0, buy())`

带条件分支
：

`# 当alpha > 0时买入，alpha < 0时卖出
trade_when(alpha > 0, buy(), sell())`

结合其他逻辑
：

`# 当波动率低于阈值且alpha为正时买入
trade_when(volatility < 0.2 and alpha > 0, buy(), hold())`

注意事项：

确保
`x`
是布尔表达式（返回
`True`
或
`False`
）。

`y`
和
`z`
需是有效的交易操作（如
`buy()`
/
`sell()`
/
`hold()`
）。

在WorldQuant Brain的模拟环境中测试策略时，建议先验证条件逻辑是否正确触发。

示例策略片段：

`def my_strategy(universe):
# 计算alpha信号
alpha = sma(close, 10) - sma(close, 20)

# 交易规则
trade_when(alpha > 0, buy(), sell())

return universe`
- [code_template] `trade_when(x, y, z)`
- [code_template] `trade_when(alpha > 0, buy())`
- [code_template] `trade_when(alpha > 0, buy(), sell())`
- [code_template] `trade_when(volatility < 0.2 and alpha > 0, buy(), hold())`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
