---
title: "【Alpha灵感】Slowly Incorporated News and the Cross-Section of Stock Returns"
type: forum_insight
permalink: memory/forum_insights/forum_19514322953495_-alpha-slowly-incorporated-new
item_id: 19514322953495
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】Slowly Incorporated News and the Cross-Section of Stock Returns

## Observations
- [summary] 文章标题和作者

Tomorrow's Fish and Chip Paper? Slowly Incorporated News and the Cross-Section of Stock Returns

Ran Tao, Chris Brooks, Adrian Bell

论文链接：
https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3363648

概述：论文作者使用双重分类方法将股票分为9类。第一次分类基于调整后的回报，将股票分为高回报（HR）、中回报（MR）和低回报（LR）三类。在每类股票中，再根据新闻情绪进行第二次分类，将股票分为高（HS）、中（MS）和低（LS）三类。这样就得到了3 * 3 = 9 类股票组合。其中，高回报低新闻情绪（HRLS）和低回报高新闻情绪（LRHS）的股票组合称为
慢性吸收新闻（SI）
，而高回报高新闻情绪（HRHS）和低回报高新闻情绪（LRLS）的股票组合称为
急性吸收新闻（QI）
。 后续的研究重点关注了 SI 和 QI 这两类股票组合。研究发现，SI 对回报具有较高的预测能力。

Alpha构建思路：分类后直接取SI组的sentiment作为因子，只对SI组的进行操作。

• 相关的数据集

Term

Datafield

Dataset

news sentiment score

scl12_sentiment

https://platform.worldquantbrain.com/data/data-sets/socialmedia12

return

returns

https://platform.worldquantbrain.com/data/data-sets/pv1

Setting

`monthly_stock_returns = ts_mean(returns, 21);
news_sentiment_scores = (scl12_sentiment - ts_mean(scl12_sentiment, 21))/ts_std_dev(scl12_sentiment, 21);
return_sort = bucket(rank(monthly_stock_returns), range="0.0, 1.0, 0.3333");
LRHS = if_else(
rank(monthly_stock_returns)<0.333333,
if_else(
group_rank(news_sentiment_scores,return_sort)>0.666667,
1, 0
),
0
);
HRLS = if_else(
rank(monthly_stock_returns)>0.666667,
if_else(
group_rank(news_sentiment_scores, retu`
- [code_template] `ts_mean(returns, 21)`
- [code_template] `ts_mean(scl12_sentiment, 21))/ts_std_dev(scl12_sentiment, 21)`
- [code_template] `bucket(rank(monthly_stock_returns), range="0.0, 1.0, 0.3333")`
- [code_template] `rank(monthly_stock_returns)`
- [code_template] `group_rank(news_sentiment_scores,return_sort)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
