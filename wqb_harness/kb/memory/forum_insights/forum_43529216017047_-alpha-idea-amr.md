---
title: "【Alpha Idea】价值动量分位与高相关度新闻的 AMR 因子化尝试"
type: forum_insight
permalink: memory/forum_insights/forum_43529216017047_-alpha-idea-amr
item_id: 43529216017047
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, low_margin]
---

# 【Alpha Idea】价值动量分位与高相关度新闻的 AMR 因子化尝试

## Observations
- [summary] 研究范围：AMR / TOP600 / Delay 1。本文分享的是研究思路、数据处理和实现路径，不构成投资建议。

1. 核心 Idea

这次的起点是一个很朴素的观察：价值动量类模型给的是相对稳定的“基本面/价格共同作用后的排序”，而新闻事件相关度更像短期注意力过滤器。单独看价值动量，容易慢；单独看新闻相关度，又容易被噪声新闻或事件簇扰动。因此我尝试把二者放在同一 0-100 分位语义下，寻找“已有估值动量支撑，或出现高相关度新闻催化”的股票。

直觉上，AMR 市场的大盘/行业信息扩散较快，但中小范围内的公司级事件仍可能存在短期定价滞后。若某只股票本身处在较好的区域价值动量排序，同时近期新闻事件与该股票高度相关，那么市场后续重新定价的概率可能更高。反过来，如果新闻相关度很低，就不应该让新闻字段主导信号。

2. 数据处理

主要用了两个字段：

`region_value_momentum_rank_float`
：
`model39`
数据集中的 MATRIX 字段，含义是 Value-Momentum Model 在区域内的 1-100 浮点分位排名。

`nws18_event_relevance`
：
`news18`
数据集中的 VECTOR 字段，含义是新闻事件在该故事中的相关度，取值大致为 0-100。

关键处理步骤：

对 VECTOR 新闻字段先用
`vec_avg(...)`
折叠到股票-日期层面，避免直接把事件级数组拿去做横截面比较。

因为两个字段都接近 0-100 的分位/评分语义，先用
`max(...)`
保留“模型排序强”或“新闻催化强”的一侧，而不是做简单相加。

再用
`quantile(...)`
做横截面分布标准化，降低不同日期上分布形态变化带来的影响。

用
`group_scale(..., exchange)`
控制交易所层面的尺度差异，避免某个 exchange 的整体分布抬升直接变成仓位偏置。

最后用
`sqrt(...)`
压缩尾部，避免极端高分样本吃掉太多权重。

3. 实现方式

核心构造可以写成下面的伪代码：

`news_relevance = vec_avg(nws18_event_relevance)
raw_signal = max(region_value_momentum_rank_float, news_relevance)
normalized_signal = quantile(raw_signal)
alpha = sqrt(group_scale(normalized_signal, exchange))`

对应 FastExpr 版本：

`sqrt(group_scale(quantile(max(region_value_momentum_rank_float, vec_avg(nws18_event_relevance))), exchange))`

本次设置：

Region：AMR

Universe：TOP600

Delay：1

Neutralization：SUBINDUSTRY

Decay：20

Truncation：0.08

回测结果摘要：

IS Sharpe：1.85

IS Fitness：1.80

IS Turnover：9.93%

IS Margin：0.002387

OS Sharpe：1.85

当前状态：A
- [code_template] `vec_avg(...)`
- [code_template] `quantile(...)`
- [code_template] `group_scale(..., exchange)`
- [code_template] `vec_avg(nws18_event_relevance)`
- [code_template] `quantile(raw_signal)`
- [code_template] `group_scale(normalized_signal, exchange))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
