---
title: "【Alpha Idea】时序标准化回归残差通用因子模板在option数据集的应用"
type: forum_insight
permalink: memory/forum_insights/forum_43609793096215_-alpha-idea-opti
item_id: 43609793096215
votes: 0
tags: [forum, self_correlation]
---

# 【Alpha Idea】时序标准化回归残差通用因子模板在option数据集的应用

## Observations
- [summary] 概述

由于本人分到GLB的theme,发现在option数据集里提交的alpha比较少，所以在思考改用什么样的模板来回测option数据集, 考虑到option数据集的数据相关性比价高，跟 AI讨论后采用 ts_regression (ts_zscore (a, 500), ts_zscore (b, 500), 500, rettype=2) 来回测。本人在使用这个模板后，在GLB区域和KOR区域取得了比较好的alpha。

根据option数据集的分配的字段，ai解释如下：基于 opt4 这套字段集合，
`ts_regression(ts_zscore(a, lookback), ts_zscore(b, lookback), lookback, rettype=2)`
模板可以利用期权盘口、标的股本与收益类数据构建残差 Alpha。这套 opt4 字段不包含 IV、希腊字母，核心可用信号来源集中在
期权买卖盘报价、价格、收益、成交量、调整因子、流通股本
。模板的核心逻辑依然是剥离标的价格时序联动效应，提取期权盘口、量能维度脱离标的历史关系的独立异动，用来捕捉期权市场供需带来的增量定价信息。

1. 核心 Idea

核心逻辑：opt4 数据集提供期权合约的盘口报价、价格序列、收益、成交量、股本及价格调整因子。期权的 bid/ask、成交量天然会跟随底层标的价格涨跌，这部分属于可被标的价格解释的 Beta，没有额外预测信息。 采用时序回归残差模板，将期权侧指标作为因变量
`a`
，标的价格作为基准自变量
`b`
，剥离标的价格的时序驱动，得到残差。残差代表期权盘口、成交强度出现了标的价格无法解释的异动，反映期权市场买卖供需、资金订单压力的独立变化。 经济学含义：当期权最优买价、成交量在控制标的历史联动关系后显著偏高，代表期权端买盘力量异常增强；残差偏低则代表期权端抛压或流动性收缩。这类期权盘口的非预期变动，可能提前反映市场对底层个股的预期变化。

2. 数据处理

opt4 可用字段清单：

`opt4_adjfactor`
：价格调整因子（拆股、分红调整系数）

`opt4_ask`
：期权最优卖价

`opt4_bid`
：期权最优买价

`opt4_close`
：期权收盘价

`opt4_open`
：期权开盘价

`opt4_retfactor`
：收益调整因子

`opt4_return`
：期权合约收益率

`opt4_secpr_volume`
：期权成交量

`opt4_shareoutstanding`
：对应标的流通股本

预处理步骤：

时序 Z-score 标准化：对选定的期权侧指标
`a`
、基准标的指标
`b`
，使用相同回看窗口做
`ts_zscore`
，消除指标自身长期均值与波动率差异，解决不同合约量级不可比问题。

滚动时序回归：标准化后的
`a`
为 y，标准化
`b`
为 x，在同一窗口拟合一元线性回归；
`rettype=2`
输出残差。

字段前置清洗：利用
`opt4_adjfactor`
、
`opt4_retfactor`
对价格、收益做复权修正；用
`opt4_shareoutstanding`
可把成交量转为成交占流通股本比例，作为新的
`a`
指标；过滤掉 bid/ask 缺失、成交量为 0 的低流动性期权合约。

3. 实现方式

基础模板表达式

`ts_regression(ts_zscore(opt4_bid, 500), ts_zscore(opt4_close, 500), 500, rettype=2)`

opt4 字段衍生可直接使用的表达式：

期权卖价残
- [code_template] `ts_regression (ts_zscore (a, 500), ts_zscore (b, 500), 500, rettype=2)`
- [code_template] `ts_regression(ts_zscore(a, lookback), ts_zscore(b, lookback), lookback, rettype=2)`
- [code_template] `ts_regression(ts_zscore(opt4_bid, 500), ts_zscore(opt4_close, 500), 500, rettype=2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
