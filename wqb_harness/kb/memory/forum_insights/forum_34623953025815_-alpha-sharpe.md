---
title: "【内容不符直通不过】【Alpha灵感】一个保 Sharpe、冲 Fitness 的复合 Alpha 构建思路"
type: forum_insight
permalink: memory/forum_insights/forum_34623953025815_-alpha-sharpe
item_id: 34623953025815
votes: 0
tags: [forum, low_fitness, low_sharpe]
---

# 【内容不符直通不过】【Alpha灵感】一个保 Sharpe、冲 Fitness 的复合 Alpha 构建思路

## Observations
- [summary] 最近在研究如何优化 Alpha 的 Fitness 分数，特别是在不牺牲原有 Sharpe 的前提下。想和大家分享一个我近期打磨的复合因子，它融合了新闻情绪、价格行为和风控考量，在回测中表现出了不错的稳定性与净收益提升。希望能抛砖引玉，激发更多讨论。

核心思想一句话总结

寻找那些“具备持续新闻利好”的股票，等待它们出现“短期技术性回调”时买入，同时温和地偏爱那些“波动率更低”的标的，并对最终信号做“轻度时间平滑”来控制交易成本。

完整 Alpha 表达式

这个思路最终可以浓缩成一条表达式。为了清晰，我们分步展示：

基础信号 (Core Signal)
:
`Signal_A = rank(ts_sum(vec_avg(nws12_afterhsz_sl), 60))`

`Signal_B = rank(-ts_delta(close, 2))`

`Core = Signal_A * Signal_B`

风险/成本调节 (Risk & Cost Adjustment)
:
`Adjuster_C = (1 - 0.5 * rank(ts_std_dev(returns, 20)))`

`Adjusted_Core = Core * Adjuster_C`

最终平滑与归一 (Final Smoothing & Normalization)
:
`Final_Alpha = rank(ts_mean(Adjusted_Core, 3))`

下面我将拆解这个 Alpha 的每个组成部分，详细解释其背后的逻辑与对表现的贡献。

Part A: 主干信号 - 60 日新闻强度 (rank(ts_sum(vec_avg(nws12_afterhsz_sl), 60)))

做什么
：这部分是策略的基石。它将过去 60 天（约一季度）的新闻情绪信号进行累加，然后做横截面排序。排名高的股票，意味着在过去一段时间内，持续获得市场的正面关注。

直觉
：市场的热点和资金的流向往往与持续的新闻报道相关。单日的情绪爆发可能是噪声，但长达 60 日的累积热度，更有可能反映了公司基本面或市场预期的实质性变化。这为我们提供了一个相对扎实的多头筛选池。

对表现的影响
：通过累加，我们过滤掉了“一日游”行情，提高了信号的置信度和稳定性，这通常直接有利于
Sharpe Ratio
和
净收益

Part B: 入场时机 - 短期价格反转确认 (rank(-ts_delta(close, 2)))

做什么
：计算股票过去两天的价格变动，取其负值后进行排名。这意味着，
过去两天跌得越多的股票，得分越高

直觉
：这是典型的“
好消息 + 回撤买入
”逻辑。当一个由 Part A 筛选出的、基本面预期向好的股票遭遇短期抛售或技术性回调时，往往提供了性价比极高的入场点。我们利用均值回归的思路，避免了在情绪高点追涨。

对表现的影响
：这一步是提升策略“性价比”的关键。它在不破坏主线逻辑（新闻驱动）的前提下，系统性地寻找更优的买点，常见效果是
Sharpe 不降反升
，同时
净回报（Returns）
也得到改善。

Part C: 降噪器 - 轻
- [code_template] `rank(ts_sum(vec_avg(nws12_afterhsz_sl), 60))`
- [code_template] `rank(-ts_delta(close, 2))`
- [code_template] `rank(ts_std_dev(returns, 20)))`
- [code_template] `rank(ts_mean(Adjusted_Core, 3))`
- [code_template] `rank(ts_sum(vec_avg(nws12_afterhsz_sl), 60)))`
- [code_template] `rank(-ts_delta(close, 2)))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
