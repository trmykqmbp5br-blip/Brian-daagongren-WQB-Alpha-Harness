---
title: "【Alpha灵感】配对交易策略（pairs trading strategy ）"
type: forum_insight
permalink: memory/forum_insights/forum_29156521072919_-alpha-pairs-trading-st
item_id: 29156521072919
votes: 0
tags: [forum, self_correlation]
---

# 【Alpha灵感】配对交易策略（pairs trading strategy ）

## Observations
- [summary] 文章链接与名称：
https://arxiv.org/pdf/2412.12458
An Application of the Ornstein-Uhlenbeck Process to Pairs Trading

文章idea：文章中提到一种配对交易策略，计算两支股票价格差的30天滚动均值（µ）和标准差（σ），并使用这些参数来标准化价格差，得到Z分数。当Z分数超过设定的上阈值时，采取做空策略（卖出表现较好的股票，买入表现较差的股票）；当Z分数低于设定的下阈值时，采取做多策略（买入表现较差的股票，卖出表现较好的股票）。

文章基础数据字段（datafield)：价格字段使用close

Operator：

group_median：文章中提到选择两只回报率相似性最高的两只股票配对，Brain平台好像没有单独选择两只股票进行比较的操作符，考虑使用股票价格和组内的平均或中位数价格进行比较。

ts_zscore：两支股票价格差的30天滚动Z分数。

ts_rank：文章中提到一旦计算出Z分数，会映射到百分位数。百分位数是基于滚动窗口计算的，回溯期为90天，以确保百分位值与未来值进行比较。

rank：排序股票的表现。

if_else: 判断做多做空的条件，考虑既做多也做空策略，应该也可以只做多或只做空。

Region：USA

Universe：TOP3000

Decay：0

Neutralization：INDUSTRY

初步的表达式：

```

s = close - group_median(close, densify(industry));

z = ts_zscore(s, 30);

z_percentile = ts_rank(z, 90);

performance = rank(z_percentile);

up_th = 0.75;

down_th = 0.25;

alpha = if_else(z_percentile > up_th, -performance, if_else(z_percentile < down_th, 1-performance, 0));

alpha

```

回测结果：

有明显信号，虽然相关性比较高，但也表明了策略确实有效。考虑在Data中寻找能代表股票表现的字段，替换初始表达式中的performance，找到dataset：Global Fundamental Data（fundamental28）。

Alpha的模板

```

s = close - {group_op}(close, densify({group}));

z = ts_zscore(s, 30);

z_percentile = ts_rank(z, 90);

performance = rank({performance});

up_th = {up_th};

down_th = {down_th};

alpha = if_else(z_percentile > up_th, -performance, if_else(z_percentile < down_th, 1-performance, 0));

alpha

```
- [code_template] `group_median(close, densify(industry))`
- [code_template] `ts_zscore(s, 30)`
- [code_template] `ts_rank(z, 90)`
- [code_template] `rank(z_percentile)`
- [code_template] `if_else(z_percentile > up_th, -performance, if_else(z_percentile < down_th, 1-performance, 0))`
- [code_template] `rank({performance})`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
