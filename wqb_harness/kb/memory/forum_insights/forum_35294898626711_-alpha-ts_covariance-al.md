---
title: "【Alpha模板】情绪数据中用ts_covariance构建alpha模板"
type: forum_insight
permalink: memory/forum_insights/forum_35294898626711_-alpha-ts_covariance-al
item_id: 35294898626711
votes: 0
tags: [forum, high_turnover]
---

# 【Alpha模板】情绪数据中用ts_covariance构建alpha模板

## Observations
- [summary] 1. 模板内容及效果

基本模板：

`ts_covariance(<datafield1>,<datafield2>,<days>)`

其中datafield1/datafield2均选自Sentiment21 dataset。

这个idea的出现其实是因为我用了Genius rank插件发现自己没用过ts_covariance。在论坛里直接搜索了ts_covariance试图省事想直接找个模板套用，跳出来的是Weijie老师之前发过的一系列"
推荐使用的数据 USA D1 TOP3000 NEWS12__partXXX（未检查数据类型）
"的帖子。News数据集和Sentiment数据集有一定相似性，所以为了降低Corr我就又找了个还没什么人用的Sentiment21数据集跑了跑，效果还是可以的。

这个基础模板只算是个一阶模板，大家外面可以自行再套signed_power/hump/trade_when等等进行进一步优化。除此之外我为了优化六维没有进一步再加operator优化效果了。下图是我在EUR/TOP2500提交的其中两个Alpha示例

虽然模板简单，跑出来效果还是不错的，交出来的alpha还能当RA，说明新数据集跑的人应该不多。

2.模板内容分析

`ts_covariance(y, x, d)`

协方差(covariance)是衡量两个变量如何一起变动的统计量。如果两个变量倾向于同时高于或低于它们的平均值，则协方差为正。如果一个变量倾向于高于其平均值而另一个变量倾向于低于其平均值，则协方差为负。

比如说我们的alpha是

`-ts_covariance(负面情绪，正面情绪，d)`

那么，当d天内负面情绪得分明显降低，正面情绪得分明显升高时，这个表达式的值就会明显增大提示做多；反之则提示做空。

3.个人对该模板的想法

其实一开始我在脑补跑这个模板的结果的时候，还以为这个模板跑出来alpha的会是turnover非常高的alpha(捕捉短期情绪的剧烈波动从而做多/做空)。但最后根据结果来看，单就这个模板而言days较短时跑出的alpha结果都比较一般。我最后交的几个alpha 的days 都是设定在63/252/504等等中长期时间。

我简单查了一篇文献来寻找原因(还没仔细读)

Investor Sentiment in Asset Pricing Models: A Review of Empirical Evidence

文献中提到

The prevalence of the reversal effect of the sentiment, which means that the impact of sentiment on returns usually was reversed
with the same magnitude after 4 or 5 days

所以我猜，我设想的那种短期的这种剧烈情绪波动可以用来设计一些均值回归的alpha来获利？

4.总结

可以看到这个模板最初的idea其实只是来源于论坛的老帖子，只是换了个新dataset就跑出了不错的结果，这对大家来说都是一个比较简单易行的方法，可以多多尝试。

同时，我这个模板其实只是
- [code_template] `ts_covariance(<datafield1>,<datafield2>,<days>)`
- [code_template] `ts_covariance(y, x, d)`
- [code_template] `ts_covariance(负面情绪，正面情绪，d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
