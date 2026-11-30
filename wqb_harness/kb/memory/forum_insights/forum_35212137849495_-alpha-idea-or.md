---
title: "【alpha idea】短期动量or短期反转？使用偏差显著性”指标衡量"
type: forum_insight
permalink: memory/forum_insights/forum_35212137849495_-alpha-idea-or
item_id: 35212137849495
votes: 0
tags: [forum, low_sharpe]
---

# 【alpha idea】短期动量or短期反转？使用偏差显著性”指标衡量

## Observations
- [summary] 参考文献：Chen, Y., H. Wang, and J. Yu (2025). Salience and Short-term Momentum and Reversals. Working paper.

近期读论文《Salience and Short-term Momentum and Reversals》时，有一个启发值得关注。作者提出“偏差显著性”（DS）指标，用来衡量一只股票相对同行有多突出。结果发现，如果一只股票的表现特别显眼（高 DS），市场往往会因为过度关注而出现短期反转；而那些不显眼的股票（低 DS），信息反应不足，更容易延续之前的走势，形成动量效应。文章主要研究了一个典型的反转因子：上一个月收益率，按照传统的理解，一个月的收益率代表的是股票市场中著名的 short-term reversal（短期反转）因子，即过去一个月表现更好（差）的股票，在下个月的收益率往往更低（高）。作者按照 DS指标 在截面上把股票分成五组，每个组合构造多空组合，结果发现在 DS 低的组中，反转消失了，取而代之的是短期动量。交易思路上看，DS 可以作为一个“开关”，决定我们是用动量还是反转的逻辑。比如，在低 DS 区间，继续跟随赢家；而在高 DS 区间，则反向操作，捕捉回调。

研究目的：我尝试在平台上复现文章的指标构建，验证股票上月度收益率这个反转因子是否在低DS区间内是动量而非反转趋势。

指标和alpha设定：在 Hirshleifer 等人的研究中，核心变量为“偏差显著性”（Deviation Salience, DS）。设定某股票 ii 在 tt 月的收益为Rit，同行组平均收益为Rit-peer ，则有

实证结果表明，高 DS 股票在下月呈现反转效应，而低 DS 股票表现为动量效应。论文中作者使用分析师覆盖度来定义同行企业，由于我没有在data里找到符合描述的数据。在 WQ BRAIN 的实现中，我采用过去 21 日个股收益作为 Rit ，以行业均值作为Rit-peer ，最终构造了如下2个alpha

`R1M = close / ts_delay(close, 21) - 1; R1M #上个月收益率因子`

`R1M = close / ts_delay(close, 21) - 1; peer= group_mean(R1M, 1,industry); #同行企业均值收益率 diff = group_neutralize(R1M,industry); DS = abs(diff) / (abs(R1M) + abs(peer)); #偏差显著性 if_else(rank(DS)<0.2,R1M,NAN)`

对ALPHA1进行回测得到如下结果

通过回测发现pnl斜率为负是一个典型的反转信号。

第二个alpha构建了DS的指标，并提供ifelse函数控制，只交易rank（ds）小于0.2的股票，核心因子仍是第一个alpha，通过回测发现，pnl斜率为正，夏普比率也变成了0 .86，该alpha变成了一个动量信号，趋势发生了逆转，与原论文的结论相符合。此外我
- [code_template] `ts_delay(close, 21)`
- [code_template] `group_mean(R1M, 1,industry)`
- [code_template] `group_neutralize(R1M,industry)`
- [code_template] `if_else(rank(DS)<0.2,R1M,NAN)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
