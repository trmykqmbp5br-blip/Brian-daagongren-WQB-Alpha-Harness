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

核心逻辑：opt4 数据集提供期权合约的盘口报价、价格序列、收益、成交量、股本及价格调整因子。期权的 bid/ask、成交量天然会跟随底层标的价格涨跌，这部分属
- [code_template] `ts_regression (ts_zscore (a, 500), ts_zscore (b, 500), 500, rettype=2)`
- [code_template] `ts_regression(ts_zscore(a, lookback), ts_zscore(b, lookback), lookback, rettype=2)`
- [code_template] `ts_regression(ts_zscore(opt4_bid, 500), ts_zscore(opt4_close, 500), 500, rettype=2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
