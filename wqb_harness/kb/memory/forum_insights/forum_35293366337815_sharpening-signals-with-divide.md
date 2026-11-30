---
title: "Sharpening Signals with divide() and ts_std_dev"
type: forum_insight
permalink: memory/forum_insights/forum_35293366337815_sharpening-signals-with-divide
item_id: 35293366337815
votes: 0
tags: [forum, low_sharpe]
---

# Sharpening Signals with divide() and ts_std_dev

## Observations
- [summary] Normalizing by volatility is common:
`divide(signal, ts_std_dev(signal, d))`
. But sometimes this shrinks signal strength too much. Have you tested volatility-adjusted signals versus raw ranks in production? Does scaling actually improve performance after costs, or just look good in backtests?
- [code_template] `ts_std_dev(signal, d))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
