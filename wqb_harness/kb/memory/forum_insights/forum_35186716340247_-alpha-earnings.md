---
title: "[Alpha模板]Earnings数据集模板分享"
type: forum_insight
permalink: memory/forum_insights/forum_35186716340247_-alpha-earnings
item_id: 35186716340247
votes: 0
tags: [forum, high_turnover]
---

# [Alpha模板]Earnings数据集模板分享

## Observations
- [summary] 模板公式如下

`signal = <dataprocess_op/>(-group_backfill(vec_max(<nws77/>),country,60, std = 4.0)); ts_decay_linear(<ts_Statistical_op/>(signal, 90),5, dense = false)`

模板中的变量使用
< />
进行了声明，总共三个变量。

具体变量1：<nws77/>: EUR region TOP2500 universe, DataSet ID：
nws77
. DataFields Type: Vector.

具体变量2：<dataprocess_op/>: quantile(x)、winsorize(x)等，对
数据进行整理
的函数。

具体变量3：<ts_Statistical_op/>: ts_ir(x,days) 、ts_zscore(x,days)、ts_entropy(x,days)等，计算信号
复合统计指标
的函数。

注：ts_decay_linear也可以替换成jump_decay和ts_decay_exp_window(x, d, factor = f)这些
Time Series: Decay, Smoothing, and Turnover Control (时间序列：衰减、平滑和周转控制)
的函数
因为这些函数的参数数量不一致，为了简洁，该模板就写死了ts_decay_linear。

搜索空间的大小：以数据集
nws77
为例的话，大约是29*2*3=179个。
nws77
有29个数据字段。

nws77数据特征分析：
总结一下
nws77
数据集中代表字段
nws77_sentiment_impact_projection
的数据分布，并用ai加以整理后就是：分布特征，数据分布高度集中且呈负偏态（左偏），众数显著地出现在-0.18附近。数值以负值为主，这表明整体的情绪预测偏向谨慎或看跌。稀疏性与覆盖率，该数据集极其稀疏，存在大量NaN（缺失）值。然而，数据覆盖率（即非缺失值的数量）自2013年以来呈现强劲的上升趋势，并表现出明显的季度性规律，这与企业财报的发布周期相符。时间序列性质，该数据为事件驱动型，而非连续的时间序列。针对特定实体的数据更新频率较低，且对应于财报电话会议等离散事件。非缺失值（Non-NaN）与非缺失且非零值（Non-NaN and Non-Zero）的数量几乎完
- [code_template] `group_backfill(vec_max(<nws77/>),country,60, std = 4.0))`
- [code_template] `ts_decay_linear(<ts_Statistical_op/>(signal, 90),5, dense = false)`
- [code_template] `quantile(x)、winsorize(x)`
- [code_template] `ts_ir(x,days) 、ts_zscore(x,days)、ts_entropy(x,days)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
