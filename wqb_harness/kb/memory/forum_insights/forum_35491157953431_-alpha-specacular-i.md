---
title: "【ALpha灵感】新人首次跑出Specacular 因子的一些idea分享（入门级期权因子）"
type: forum_insight
permalink: memory/forum_insights/forum_35491157953431_-alpha-specacular-i
item_id: 35491157953431
votes: 0
tags: [forum, general]
---

# 【ALpha灵感】新人首次跑出Specacular 因子的一些idea分享（入门级期权因子）

## Observations
- [summary] 大家好！作为一个小白，最近我在调试因子的时候，首次被平台上被评为了 “Specacular”，这份认可真的让我特别激动 —— 毕竟这不仅是对我这段时间研究的肯定，更意味着这个因子背后的逻辑，可能真的能给大家带来一些新的思考。

话不多说，直接上alpha：

signal = implied_volatility_call_180 - implied_volatility_put_180;
信号 = 180 天隐含波动率看涨期权 - 180 天隐含波动率看跌期权；

vol_group = bucket(rank(historical_volatility_90), range="0,1,0.25");
vol_group = 桶状分组（历史波动率 90 的排名，范围 = "0,1,0.25"）；

trade_when(pcr_oi_180< 0.9, group_neutralize(signal, vol_group)*anl4_fcfps_flag,-1);
当 pcr_oi_180 小于 0.9 时，执行交易：对信号进行 vol_group 分组中和处理后乘以 anl4_fcfps_flag，否则返回 -1。

这个期权因子其实非常简单，但我今天想把这个因子的设计思路来讲讲。整个因子其实是 “信号构建 - 风险控制 - 交易触发” 的三层逻辑，每一层都对应着经典的金融理论，咱们一层一层说。

1、信号构建：
这一步的核心是构建 “波动率价差信号”，背后对应的是新手课就有的
期权定价理论（BS 模型延伸）
和
投资者情绪理论。毕竟假设在理想的无套利市场中，对于相同到期日、相同行权价的认购（Call）和认沽（Put）期权，根据 “看跌 - 看涨平价公式”（Put-Call Parity），它们的隐含波动率理论上应该相等 —— 因为两者都反映了标的资产未来的 “不确定性”。但现实市场中，这两个波动率往往会出现偏差，而这个偏差，恰恰是我们捕捉机会的关键。

PS:这里我测试过30天，60天，90天的数据，都没有180天明显，可能背后是因为长期期权的隐含波动率更能反映 “趋势性预期”，而非短期情绪扰动。实际上短期期权容易受突发消息（比如财报、政策）影响，波动率波动大、噪音多；但 180 天属于中期维度，其波动率价差更能过滤短期杂音，体现市场对标的 “中期趋势” 的真实看法，这也是信号能稳定有效的重要前提。

2、风险控制：
二个公式我参考了我们中文论坛上前人分享的模版，对90天历史波动率排名后，按0-1区间、0.25步长分组，这一步是整个因子的 “风险控制核心”，背后对应的是波动率聚类理论（GARCH 模型的核心思想） 和风险分层原则。

做交易的战友都知道，不同
标的的 “波动率属性” 完全不同。像大A里面成长股的历史波动率可能常年在 30% 以上，而蓝筹股可能只有 10% 左右，所以如果直接把这两类标的放在一起比较 “波动率价差信号”，就会犯以偏概全的错误：成长股的 “IV_Call - IV_Put=5%”，可能只是正常波动；但蓝筹股的同样 5%，可能已经是极强的看多信号。
​所以我按照
- [code_template] `bucket(rank(historical_volatility_90), range="0,1,0.25")`
- [code_template] `trade_when(pcr_oi_180< 0.9, group_neutralize(signal, vol_group)*anl4_fcfps_flag,-1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
