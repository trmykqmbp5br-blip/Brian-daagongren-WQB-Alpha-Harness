---
title: "【Alpha灵感】从价量看技术指标总结 (Technical Indicator)"
type: forum_insight
permalink: memory/forum_insights/forum_20278408956439_-alpha-technical-i
item_id: 20278408956439
votes: 0
tags: [forum, high_turnover]
---

# 【Alpha灵感】从价量看技术指标总结 (Technical Indicator)

## Observations
- [summary] 老师们、同学们大家好。 经过一段时间的研究如何使用价量数据集创建技术指标，今天我想分享一些我已经实现的指标。本文将不断更新新指标。 如果我没有正确实施 alpha，如果您能提供额外的指标或建议，我将感到荣幸和荣幸。

什么是技术指标？
技术指标是由遵循技术分析的交易者使用的证券或合约的价格、交易量和/或未平仓合约产生的启发式或基于模式的信号。

通过分析历史数据，技术分析使用指标来预测未来的价格走势。 常见技术指标的示例包括相对强弱指数 (RSI)、资金流量指数 (MFI)、随机指标、移动平均收敛散度 (MACD) 和布林线 (Bollinger Bands®)。

技术指标有两种基本类型：

叠加：使用与价格相同比例的技术指标，绘制在股票图表上价格的顶部。 示例包括移动平均线和布林带®。
振荡指标：在局部最低值和最高值之间振荡的技术指标绘制在价格图表的上方或下方。 示例包括随机震荡指标、MACD 或 RSI。

技术指标示例
下图显示了一些最常见的技术指标，包括移动平均线、RSI 和 MACD。

在此示例中，50 天和 200 天移动平均线绘制在价格上方，以显示当前价格相对于历史平均线的位置。 在这种情况下，50 日移动平均线高于 200 日移动平均线，这表明总体趋势是积极的。 图表上方的 RSI 显示了当前趋势的强度，在本例中为中性 49.07。 图表下方的 MACD 显示两条移动平均线如何收敛或背离——在本例中略显看跌。

1. RSI - Relative Strength Index

Link:
https://www.investopedia.com/terms/r/rsi.asp

window = 20;

offset = 0.02; delta = ts_delta(vwap, 1);

RS = ts_sum((delta>0 ? delta : 0), window) /ts_sum((delta<0 ?delta : 0), window) + offset; RSI = 100 - 100/RS ;

-hump_decay(-RSI, p = 4, relative = False)

2. Bollinger Bands

Link:
https://www.investopedia.com/terms/b/bollingerbands.asp

window = 20;

tp =(high+low+close)/3;

MA= ts_mean(tp,window);

BOLU = MA + t
- [code_template] `ts_delta(vwap, 1)`
- [code_template] `ts_sum((delta>0 ? delta : 0), window) /ts_sum((delta<0 ?delta : 0), window)`
- [code_template] `ts_mean(tp,window)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
