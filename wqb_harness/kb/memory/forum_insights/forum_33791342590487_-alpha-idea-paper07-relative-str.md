---
title: "【Alpha Idea】paper07 Relative Strength Strategies for Investing动量因子还是反转因子"
type: forum_insight
permalink: memory/forum_insights/forum_33791342590487_-alpha-idea-paper07-relative-str
item_id: 33791342590487
votes: 0
tags: [forum, general]
---

# 【Alpha Idea】paper07 Relative Strength Strategies for Investing动量因子还是反转因子

## Observations
- [summary] 参考原文：
https://support.worldquantbrain.com/hc/en-us/community/posts/15602317429655-Research-Paper-07-Relative-Strength-Strategies-for-Investing

原文的主要思想如下：

RANKING

Each month the ten sectors are ranked on trailing total return including dividends. We use varying periods of measurement ranging from one to twelve months, as well as a combination of multiple months. For example: If we are examining relative strength at the one month interval on December 31st 2009, we would simply sort the ten sectors by their prior month (December 2009) total returns including dividends. For the three month period, we would sort the ten sectors by their three month (October 2009-December 2009) total returns including dividends.

BUY RULE

The system invests in the top X sectors. For Top 1, the system is 100% invested in the top ranked sector. For Top 2, the system is 50% invested in each of the top two sectors. For Top 3, the system is 33% invested in each of the top three sectors.

SELL RULE

Since the system is a simple ranking, the top X sectors are held and if a sector falls out of the top X sectors it is sold at the monthly rebalance and replaced with the sector in the top X.

个人理解应该就是计算各个板块过去1月的的回报率之和，并在截面上排序，做多排序前面的板块，看着是一个momentun alpha。论文中分别采用过去1,3,6,9,12月, 以及分别做多Top1, Top2，Top3板块，都能获得一定的超额收益。

alpha初始实现如下：

group_mean(returns, volume, sector)： 按照sector进行分组，按照volume加权对returns计算平均值

rank(ts_sum(group_mean(returns, volume, sector), 22))：对过去22天进行求和，最后再横截面上进行排序

`sector_ret_rank = rank(ts_sum(group_mean(returns, volume, sector), 22)); # 252`
- [code_template] `group_mean(returns, volume, sector)`
- [code_template] `rank(ts_sum(group_mean(returns, volume, sector), 22))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
