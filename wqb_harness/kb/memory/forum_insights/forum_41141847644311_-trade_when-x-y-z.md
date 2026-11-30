---
title: "换个角度，理解一下trade_when(x, y, z) 方法"
type: forum_insight
permalink: memory/forum_insights/forum_41141847644311_-trade_when-x-y-z
item_id: 41141847644311
votes: 0
tags: [forum, high_turnover]
---

# 换个角度，理解一下trade_when(x, y, z) 方法

## Observations
- [summary] 在WorldQuant BRAIN平台上，trade_when(x, y, z) 是一个极其重要且实用的算子，它的核心作用是控制交易节奏、降低换手率、减少交易成本。最通俗的方式理解它，可以把它想象成“看天吃饭的智能交易员”。

1.核心语法：trade_when(条件, 买入目标, 卖出目标)

官方定义是：当“条件”为真时，向“买入目标”调仓；当“条件”为假时，向“卖出目标”调仓。但为了更好记，你可以这样理解：

x (条件)：就是“天时”或者“开关”。天时好，开关打开，我允许你交易；天时不好，开关关闭，你给我老老实实持仓不动。

y (买入目标)：开关打开时，我要买成什么样？（通常放你的Alpha因子）

z (卖出目标/安全垫)：开关关闭时，我保持什么样？（通常放0，代表清仓；或者放当前持仓，代表锁仓）

2.通俗理解，三种经典用法

2.1：条件触发型交易（开关模式）

公式：trade_when(条件, alpha, 0)

解释：只有当“条件”满足时，我才根据alpha建仓；条件不满足时，一律清仓（0）！

2.2：锁仓/止损型交易（Hold模式）

公式：trade_when(条件, alpha, hold()) 或者 trade_when(条件, alpha, 之前的价格)

解释：当“条件”满足时，我跟着alpha调仓；当“条件”不满足时，我不买也不卖（保持当前仓位不动），俗称“装死”。

2.3：双边切换型（多空切换）

公式：trade_when(条件, alpha做多, alpha做空)

解释：条件满足时，我按alpha做多；条件不满足时，我立刻反手按另一个信号做空。

3.数据方面举的几个例子

我们假设有一只股票A，它的原始Alpha值（你的预测得分）在4天内的变化是：[5, 8, 2, 9]。

如果不加限制，每天系统都会根据这些得分买卖，换手率极高。下面看看加了 trade_when 后会发生什么：

3.1：成交量放大时才交易（过滤冷门信号）

场景：你的Alpha因子虽然给出了得分，但你发现得分高的时候如果成交量很低，往往是假突破，很难卖出。你只想在成交量放大时才交易。

代码：trade_when(volume > ma(volume, 20), alpha, 0)

数据推演：

第1天：alpha=5，成交量爆发（条件True），执行买入，仓位变5。

第2天：alpha=8，成交量萎缩（条件False），执行清仓，仓位变0。

第3天：alpha=2，成交量萎缩（条件False）， 执行清仓，仓位变0。

第4天：alpha=9，成交量爆发（条件True），执行买入，仓位变9。

效果：完美避开了第2、3天成交量低迷时的无效交易，节省了手续费。

3.2：趋势走坏时锁仓装死（降低换手率）

场景：你是一个中线因子，不想因为短期一两天的波动就频繁买卖。只要大盘（比如沪深300）在20日均线上，你就跟着alpha调仓；一旦跌破20日均线，你就锁仓不动，等待趋势明朗。

代码：trade_when(close > ts_mean(close, 20), alpha, hold())

数据推演：

第1天：alpha=5，大盘在均线上（条件True），跟随alpha，仓位变5。

第2天：alpha=8，大盘在均线上（条件True），跟随alpha，仓位变8（发生了交易）。

第3天：alpha=2，大盘跌破均线！（条件False）， 触发hold()，仓位保持第2天的8不变！（注意：这里没有变成2，也没有清仓，就是死扛不动）。

第4天：alpha=9，大盘重回均线上（条件True），跟随alpha，仓位变9。

效果：第3天你的因子其实叫你大幅减仓（从8降到2），但因为大盘不好你选择锁仓，成功减少了一次高买低卖的折腾，换手率大幅下降。

3.3：利用市场情绪做反向对冲（进阶玩法）

场景：你有一个专门做多的Alpha因子，但你觉得当市场恐慌（VIX指数飙升）时，应该反手做空避险。

代码：trade_when(vix < 20, alpha_long, -alpha_lon
- [code_template] `trade_when(x, y, z)`
- [code_template] `trade_when(条件, 买入目标, 卖出目标)`
- [code_template] `trade_when(条件, alpha, 0)`
- [code_template] `trade_when(条件, alpha, hold()) 或者 trade_when(条件, alpha, 之前的价格)`
- [code_template] `trade_when(条件, alpha做多, alpha做空)`
- [code_template] `trade_when(volume > ma(volume, 20), alpha, 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
