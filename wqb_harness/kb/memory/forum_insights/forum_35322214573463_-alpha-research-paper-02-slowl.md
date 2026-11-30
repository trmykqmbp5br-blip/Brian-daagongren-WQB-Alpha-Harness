---
title: "【Alpha灵感】Research paper 02 Slowly Incorporated策略"
type: forum_insight
permalink: memory/forum_insights/forum_35322214573463_-alpha-research-paper-02-slowl
item_id: 35322214573463
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】Research paper 02 Slowly Incorporated策略

## Observations
- [summary] [Tomorrow's Fish and Chip Paper? Slowly Incorporated News and the Cross-Section of Stock Returns by Ran Tao, Chris Brooks, Adrian R. Bell](
https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3363648
)
# 概述

# alpha 思路

新闻的信息未能及时被市场消化，因此我们要
做多LRHS, Low Return, High Sentiment (低回报，高情绪)，做空HRLS, High Return, Low Sentiment (高回报，低情绪)；

# 迭代优化过程

## step1 最初模板

`return_score = <1回报因子>; # <1回报因子>可替换 sentiment_score = <2情绪因子>; # <2情绪因子>可替换 alpha = f(sentiment_score) - f(return_score) # <f()>可替换 alpha`

## <1回报因子>

- return_score = ts_mean(returns,22);
- return_score =ts_product(1 + returns, 22) - 1;

## <2情绪因子>

- sentiment_score = ts_mean(scl12_sentiment,22)
- sentiment_score = ts_mean(ts_delay(vec_avg(scl12_alltype_sentvec),1), 22);
- sentiment_score = ts_mean(vec_avg(nws18_ssc),22);

## f():对因子的数据处理

1. group1 = bucket(rank(cap),range="0.1,1,0.1");
group_zscore(sentiment_score,group1) - group_zscore(return_score,group1)

sentiment_score和return_score的量纲和数量级不一致，因此这里需要对它们做一些处理。而常见的rank（）会使得它们在数值上的差异被抹除，但我这里想要保留数值的差异，来影响最终的权重分数。
此前也考虑过直接用zscore()，这个操作符能保留数值的差异，但由于这个操作符是整个横截面进行比较，而不同的行业，或者不同市值的公司，它们受到新闻的关注也会不同。因此，比起zscore全横截面比较，我认为 group_zscore()可能会更好.

# 第一版alpha
设定

结合不同的组合，部分尝试结果如下：

`return_score =ts_mean(returns,22); sentiment = ts_mean(vec_avg(scl12_alltype_sentvec), 22); group1 = bucket(rank(cap),range="0.1,1,0.1"); alpha = group_zscore(sentiment,group1) - group_zscore(return_score,group1)`
- [code_template] `ts_mean(returns,22)`
- [code_template] `ts_product(1 + returns, 22)`
- [code_template] `ts_mean(scl12_sentiment,22)`
- [code_template] `ts_mean(ts_delay(vec_avg(scl12_alltype_sentvec),1), 22)`
- [code_template] `ts_mean(vec_avg(nws18_ssc),22)`
- [code_template] `bucket(rank(cap),range="0.1,1,0.1")`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
