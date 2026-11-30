---
title: "【Alpha Idea】Token王：市场很忙，还是只是噪声？——印度股市交易活跃度“熵”Alpha 的从零构建与失败复盘"
type: forum_insight
permalink: memory/forum_insights/forum_43326336177047_-alpha-idea-token
item_id: 43326336177047
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_margin]
---

# 【Alpha Idea】Token王：市场很忙，还是只是噪声？——印度股市交易活跃度“熵”Alpha 的从零构建与失败复盘

## Observations
- [summary] 摘要：我想研究的不是“价格会不会上涨”，而是“交易活跃度的状态是否发生了可预测的变化”。

这篇文章记录一个真实的 Alpha 从 0 到 1 的完整过程：从价格变化和短周期动量的失败尝试开始，逐步转向市场价值变化的分布熵，再经过时间窗口、非线性压缩、尾部处理、中性化和风险检查，最终得到 Alpha
`9qAM2LPo`
：

winsorize(tanh(ts_entropy(ts_returns(session_1430to1430_market_value,66),252)),std=2)

最终版本的 IS Sharpe 为
2.00
，Fitness 为
1.99
，Turnover 为
0.0703
，Margin 为
0.003528
，最大回撤为
0.0903

一、核心 Idea：从“方向预测”切换到“状态预测”

1.1 灵感不是“找一个更复杂的公式”

最初的问题很朴素：同一个市场里，有些股票的交易活跃度变化平稳，有些股票却会在一段时间内反复出现“突然放大、突然收缩、重新放大”的状态切换。这种差异未必直接告诉我们下一天涨跌方向，却可能告诉我们资金参与度、信息到达、机构调仓、流动性供给和交易拥挤是否正在切换。

因此我把研究问题改写成：

如果一只股票的交易活跃度变化在较长窗口内呈现出更高的分布不确定性，这种“状态差异”是否能够形成稳定的横截面信号？

这里的“
- [code_template] `winsorize(tanh(ts_entropy(ts_returns(session_1430to1430_market_value,66),252)),std=2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
