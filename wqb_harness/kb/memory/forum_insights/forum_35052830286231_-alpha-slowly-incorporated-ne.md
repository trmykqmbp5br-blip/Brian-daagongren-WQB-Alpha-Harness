---
title: "【Alpha 灵感】Slowly incorporated News and the Cross-section of Stock Returns"
type: forum_insight
permalink: memory/forum_insights/forum_35052830286231_-alpha-slowly-incorporated-ne
item_id: 35052830286231
votes: 0
tags: [forum, self_correlation]
---

# 【Alpha 灵感】Slowly incorporated News and the Cross-section of Stock Returns

## Observations
- [summary] Tomorrow's Fish and Chip Paper? Slowly incorporated News and the Cross-section of Stock Returns

原文WQ平台链接：
https://support.worldquantbrain.com/hc/en-us/community/posts/14302034193687-Research-Raper-02-Tomorrow-s-Fish-and-Chip-Paper-Slowly-incorporated-News-and-the-Cross-section-of-Stock-Returns

原文链接：
https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3363648

概述：作者认为新闻中所包含信息的扩散速度存在横截面差异。并将按照新闻对股价的影响划分为“对新闻慢速反应股价”与“对新闻快速反应股价”。根据这两类新闻对股票进行分类所形成的收益差，能够带来统计上的显著利润。这一超额收益无法用其他常见风险因子来解释，并且在考虑交易成本后依然稳健。

数据：作者在文章中用到了1979年到2016年期间在纽约证券交易所（NYSE）、美国证券交易所（AMEX）和纳斯达克（NASDAQ）上市的共同美国股票的公司层面新闻。

所以本文在WQ平台设置中使用UNIVERSE：TOP 3000  NEUTRALIZATION：MARKET

一、 Alpha思路：初步的表达式

使用相关性的绝对值排名来区别“对新闻慢速反应股价” 与“对新闻快速反应股价”，时间跨度为22个交易日

DATA = ts_backfill(scl12_sentiment,22);

SQR = rank(abs(ts_corr(DATA,returns,22)));

使用ts_regression得到66个交易日内回报率与22天之前新闻之间的关系

Alpha=rank(-ts_regression(returns,ts_delay(DATA,22),66,lag=0,rettype=0);

使用trade_when先对“对新闻慢速反应股价”进行定性分析,此处先取相关性绝对值排名小于0.3为基准

trade_when(SQR<0.3,Alpha,-1);

设置如下
- [code_template] `ts_backfill(scl12_sentiment,22)`
- [code_template] `rank(abs(ts_corr(DATA,returns,22)))`
- [code_template] `rank(-ts_regression(returns,ts_delay(DATA,22),66,lag=0,rettype=0)`
- [code_template] `trade_when(SQR<0.3,Alpha,-1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
