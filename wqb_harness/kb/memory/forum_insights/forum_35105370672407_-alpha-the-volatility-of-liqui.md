---
title: "【Alpha灵感】The Volatility of Liquidity and Expected Stock Returns"
type: forum_insight
permalink: memory/forum_insights/forum_35105370672407_-alpha-the-volatility-of-liqui
item_id: 35105370672407
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】The Volatility of Liquidity and Expected Stock Returns

## Observations
- [summary] 标题：The Volatility of Liquidity and Expected Stock Returns

作者：Ferhat Akbas, Will J. Armstrong, Ralitsa Petkova

链接：
The Volatility of Liquidity and Expected Stock Returns by Ralitsa Petkova, Ferhat Akbas, Will J. Armstrong :: SSRN

概述：当某股票的流动性的波动率非常大时，意味着投资者在想要出售时遇到低流动性风险变高，因此可能承受较大的价格冲击（即以更低的价格才能完成所有的股票出售交易）。所以投资者在遇到这种高流动性波动的股票市，通常都是看中其较高的预期回报率。以对冲流动性波动带来的风险。

实现该因子的公式为：

日度价格冲击

|r_{i,d}|是股票i在第d天的收益率绝对值。

可得|r_{i,d}|=abs(close/delay(close,1)-1)

dvol_{i,d}是股票i在第d天的交易额

可得dvol_{i,d}=volume*vwap

所以dpiof_{i,d)=abs(close/delay(close,1)-1)/(volume*vwap)

月均非流动性

illiq_(i,t)是股票i在第t月的平均非流动性水平

可得Illiq_(i,t)=ts_mean(dpiof_{i,d},20)

流动性波动率

cvilliq_{i,t}是股票i在第t月内日度非流动性的波动程度

所以cvilliq_{i,t}=st_std_dev(dpiof_{i,d},20)/illiq_(i,t)

最后为了证明流动性波动率与预期收益的关系，是否能在高波动率中获得高预期的回报。通过使用group_rank来对行业内股票的流动性波动率进行排序并回测。

可得group_rank(cvilliq_{i,t},industry)

对worldquant平台回测进行设置。

对alpha进行构建

回测结果

&nbsp
- [code_template] `ts_mean(dpiof_{i,d},20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
