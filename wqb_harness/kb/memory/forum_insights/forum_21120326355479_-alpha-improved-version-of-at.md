---
title: "【Alpha灵感】Improved Version of 'Attention: Implied Volatility Spreads and Stock Return'"
type: forum_insight
permalink: memory/forum_insights/forum_21120326355479_-alpha-improved-version-of-at
item_id: 21120326355479
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】Improved Version of "Attention: Implied Volatility Spreads and Stock Return"

## Observations
- [summary] 论文概述：使用SEC的EDGAR日志文件中新颖直接的投资者关注度衡量方法，研究者重新检验了通过投资者关注度视角的看涨-看跌隐含波动率差对股票回报的可预测性。研究发现，随着投资者关注度的提高，波动率差的回报预测性变得更加明显，这为信息交易假说提供了有力的证据，而不是错误定价假说。更重要的是，研究记录了基于波动率差和高关注度的投资组合的构建和盈利能力。一个在最受投资者关注和波动率差最大的股票上做多，在最受关注和波动率差最小的股票上做空的投资组合，能够产生2.43%的月度Fama-French 5因子alpha值。

论文链接：
https://doi.org/10.1080/15427560.2019.1692846

核心idea：投资者关注度较高的股票，若同时出现较大的期权implied volatility的spread，则有可能为informed trader在进行提前买入期权以获得最大化收益，可以预计股票在未来一段时间内走高

期权波动率数据选取：  opt4_call_vola_30d ，opt4_put_vola_30d 等不同期限的期权波动率数据

交易者关注度数据选取：brain平台具有类似SEC的EDGAR日志文件的data field Search Engine Data，但由于其coverage的时间极为短暂，仅在2021年后有大量数据，故需要采取替代数据以量度交易者关注度，本次论文选取 交易热度因子： volume/cap，与交易者情绪因子：mws85_sentiment 来取代交易者热度因子

该论文并未回测策略，故在其中并未找到Universe: TOP 200 or Neutralization

核心Alpha的 Expression1: (设置交易热度的threshold)

`ratio_1 = rank_by_side( opt4_put_vega_60d - opt4_call_vega_60d); ratio_2 = rank(volume/cap); ratio_1 * ((rank(ratio_2 )>0.9))`

核心Alpha的 Expression 2:(设置期权spread的threshold)

`ratio_1 = rank_by_side( opt4_put_vega_60d - opt4_call_vega_60d); ratio_2 = rank(volume/cap); ratio_1 * ((rank(ratio_1)>0.9) || (rank(ratio_1)<0.1)) * ratio_2`

回测表现：

Expression1 在如下setting的情况下，取得的最好表现为：

Expression2 在如下setting的情况下，取得的最好表现为：
- [code_template] `rank(volume/cap)`
- [code_template] `rank(ratio_2 )>0.9))`
- [code_template] `rank(ratio_1)>0.9) || (rank(ratio_1)<0.1))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
