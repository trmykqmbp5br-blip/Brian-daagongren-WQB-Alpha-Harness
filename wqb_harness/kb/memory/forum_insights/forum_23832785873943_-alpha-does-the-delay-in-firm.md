---
title: "【Alpha 灵感】Does the Delay in Firm-Specific Information Cause Momentum?"
type: forum_insight
permalink: memory/forum_insights/forum_23832785873943_-alpha-does-the-delay-in-firm
item_id: 23832785873943
votes: 0
tags: [forum, general]
---

# 【Alpha 灵感】Does the Delay in Firm-Specific Information Cause Momentum?

## Observations
- [summary] 论文内容：文章通过探讨公司特定信息延时(FSID)与市场动态之间的关系，重点研究了FSID如何影响股票波动率、动量和套利机会。研究发现，股票的信息不确定性放大了动量效应，因此信息不确定性较高的股票表现出更强的动量效应。由于公司特定信息对股价的影响有一定的滞后性，因此FSID较高的公司会有更高的回报率波动和更低的市场效率。

实现策略：

股票的信息不确定性和动量效应

实现方案：

1.使用收益率波动性来识别和衡量信息不确定性。
2.做多动量大且信息不确定性高的股票，做空动量小且信息不确定性低的股票。

Datafiel 选择：

收益率计算：return

动量计算：close

Operator选择：

ts_std_dev()

rank()

delay()

info_uncertainty = ts_std_dev(returns, 150);

momentum = close - delay(close, 12);

rank_info_uncertainty = rank(info_uncertainty);

rank_momentum = rank(momentum);

alpha_signal = rank_info_uncertainty * rank_momentum;

rank(alpha_signal) > 0.5 ? -(1-rank(alpha_signal)) : rank(alpha_signal);

FSID和套利限制

实现方案：

1.根据公司的信息不确定性排序。

2.做多信息不确定低的股票，做空信息不确定性高的股票。

Datafiel 选择：

收益率计算作为信息不确定性：return

&nb
- [code_template] `ts_std_dev(returns, 150)`
- [code_template] `rank(info_uncertainty)`
- [code_template] `rank(momentum)`
- [code_template] `rank(alpha_signal) > 0.5 ? -(1-rank(alpha_signal)) : rank(alpha_signal)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
