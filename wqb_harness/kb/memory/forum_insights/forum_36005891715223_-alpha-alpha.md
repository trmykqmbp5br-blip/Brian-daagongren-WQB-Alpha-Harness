---
title: "[Alpha 灵感] 基于“好波动率，坏波动率”理论的Alpha构建与优化实践"
type: forum_insight
permalink: memory/forum_insights/forum_36005891715223_-alpha-alpha
item_id: 36005891715223
votes: 0
tags: [forum, general]
---

# [Alpha 灵感] 基于“好波动率，坏波动率”理论的Alpha构建与优化实践

## Observations
- [summary] 论文来源： Good Volatility, Bad Volatility, and the Cross Section of Stock Returns

URL：
https://ssrn.com/abstract=2565660

================================================================

Abstract：

Based on intraday data for a large cross section of individual stocks and newly developed econometric procedures, we decompose the realized variation for each of the stocks into separate so-called realized up and down semi-variance measures, or “good” and “bad” volatilities, associated with positive and negative high-frequency price increments, respectively. Sorting the individual stocks into portfolios based on their normalized good minus bad volatilities results in economically large and highly statistically significant differences in the subsequent portfolio returns. These differences remain significant after controlling for other firm characteristics and explanatory variables previously associated with the cross section of expected stock returns.

文章基于高频盘中数据，将股票的已实现波动率分解为与正向价格变化相关的“好波动率”（Realized Up Semi-Variance）和与负向价格变化相关的“坏波动率”（Realized Down Semi-Variance）。
通过计算“好波动率”减去“坏波动率”并进行归一化，得到相对符号跳跃变动（Relative Signed Jump Variation, RSJ）。RSJ衡量了股票正向和负向价格跳跃之间的相对差异。
RSJ值越高，未来股票回报率越低。这种负向预测关系在经济上和统计上都非常显著，且在控制了多种已知因子（如市值、动量、异质波动率等）后依然稳健。

基础Alpha的推导

基于论文“RSJ值越高，未来回报越低”的核心思想，尝试构建能够代理“市场预期偏度”的基础Alpha，使用期权隐含波动率来捕捉市场对未来回报偏度的预期。

1.  Alpha 1: 历史回报短期相对强度 (Short-term Relative Strength of Historical Returns)
表达式：ts_rank(returns, 5)
经济学意义：该Alpha计算股票当前日回报在过去5个交易日内的相对排名。高值表示近期有较强的正向回报，可以作为“好波动”的代理。根据论文，高RSJ预示低未来回报，因此我们预期此Alpha值越高，未来回报越低。

2.  Alpha 2: 市场预期波动率比率 (Market Implied Volatility Ratio)
表达式：divide(implied_volatility_call_30, option8.implied_vol
- [code_template] `ts_rank(returns, 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
