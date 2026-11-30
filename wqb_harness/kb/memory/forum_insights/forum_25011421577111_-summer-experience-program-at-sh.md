---
title: "【Summer Experience Program at Shenzhen】挖矿日寄"
type: forum_insight
permalink: memory/forum_insights/forum_25011421577111_-summer-experience-program-at-sh
item_id: 25011421577111
votes: 0
tags: [forum, self_correlation]
---

# 【Summer Experience Program at Shenzhen】挖矿日寄

## Observations
- [summary] 1. Experience

Day 1: 学习BRAIN API的使用，搭建回测框架

Day 2: 从论文中挖掘因子，了解如何运用主信号、增强信号以及降噪提纯构造因子

Day 3: 通过在datafield中搜索提升因子表现

Day 4: 利用模板搜索因子，利用OS/IS ratio等信息进行alpha稳健性检测，并完善performance的测试

Day 5: 总结学习查漏补缺，进行项目分享

2. Difficulty Encountered

在论文中辨别无效信息与构造因子的idea

寻找合适的neutralize等运算符提升因子表现

在控制搜索域规模的同时探索更多有用的因子

3. Alpha Example Sharing

1. Template:

`signal = ts_rank(vec_stddev{fnd}, 60); signal_str = group_rank(signal, bucket(rank(cap), range='0.1,1,0.2')); pv_info = ts_rank(close, 60); pv_info_str = group_neutralize(close, bucket(rank(cap), range='0.1,1,0.2')); IR = abs(ts_mean(returns,126)/ts_std_dev(returns,126)); rank(vector_neut(vector_neut(signal_str, pv_info_str),IR))`

主信号: 基本面数据的波动率变化

过滤：市值中性化、量价信息、信息比率

存在的问题：对于大多数基本面数据，波动越大，表现可能更差

2. datafield

选择的datafiled包含基本面数据(fundamental7,fundamental72)、model数据(

'model110','other432','model211')以及其他数据('oth432',DNN预测)

3.improvement

改变模板（加负号）：

`-rank(vector_neut(vector_neut(signal_str, pv_info_str),IR))`

对matrix数据，使用ts_std_dev代替vec_stddev:

`signal = ts_rank(ts_std_dev({fnd},20), 60);`

4.可提交的因子：

signal = ts_rank(ts_std_dev(oth432_trkdpitpredictivecurrliabilities_prediction,10), 60);signal_str = group_rank(signal, bucket(rank(cap), range='0.1,1,0.2'));

pv_info = ts_rank(close, 60);

pv_info_str = group_neutralize(close, bucket(rank(cap), range='0.1,1,0.2'));IR = abs(ts_mean(returns,126)/ts_std_dev(returns,126));

-rank(vector_neut(vector_neut(signal_str, pv_info_str),IR))

4. Send a Message

对于技术基础好的同学，可以尝试分文件编写、data与code分离等良好的编程习惯。

经常记录alpha构建与发展的思路

5. Share Your Voice

Good lesson, make my alpha better. I wanna learn more about GA.

&nbsp
- [code_template] `ts_rank(vec_stddev{fnd}, 60)`
- [code_template] `group_rank(signal, bucket(rank(cap), range='0.1,1,0.2'))`
- [code_template] `ts_rank(close, 60)`
- [code_template] `group_neutralize(close, bucket(rank(cap), range='0.1,1,0.2'))`
- [code_template] `ts_mean(returns,126)/ts_std_dev(returns,126))`
- [code_template] `rank(vector_neut(vector_neut(signal_str, pv_info_str),IR))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
