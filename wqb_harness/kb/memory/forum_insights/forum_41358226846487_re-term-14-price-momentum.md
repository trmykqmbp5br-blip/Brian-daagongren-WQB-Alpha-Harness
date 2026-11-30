---
title: "Re: Term #14 : Price Momentum - Technical Implementation Insights"
type: forum_insight
permalink: memory/forum_insights/forum_41358226846487_re-term-14-price-momentum
item_id: 41358226846487
votes: 0
tags: [forum, low_sharpe]
---

# Re: Term #14 : Price Momentum - Technical Implementation Insights

## Observations
- [summary] Thank you for this intuitive analogy! The chess player example perfectly captures the essence of momentum - confidence and motivation reinforcing performance. I'd like to add a technical perspective from my alpha research experience:

In the BRAIN platform, I've found that
price momentum signals work best with a 3-6 month lookback window
(roughly 66-126 trading days). Shorter windows (like 5-22 days) tend to capture more noise, while longer windows (252+ days) often suffer from mean-reversion effects that dilute the momentum signal.

A practical implementation I've tested successfully uses
`ts_delta(close, 66)`
combined with
`rank()`
to capture cross-sectional momentum. The key insight is that
relative momentum
(comparing to other stocks) often outperforms
absolute momentum
(comparing to historical levels) in terms of Sharpe stability across different market regimes.

One caveat: momentum signals are notoriously vulnerable to market regime shifts. During 2020's COVID crash, many momentum alphas suffered significant drawdowns. I now add a
`trade_when`
condition that reduces exposure when market volatility (e.g.,
`ts_std_dev(close, 22)`
) exceeds a threshold - this simple filter can cut maximum drawdown by 30-50% while preserving most of the momentum premium.
- [code_template] `ts_delta(close, 66)`
- [code_template] `ts_std_dev(close, 22)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
