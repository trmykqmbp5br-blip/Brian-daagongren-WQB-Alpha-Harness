---
title: "Combining trade_when with Volatility Filters"
type: forum_insight
permalink: memory/forum_insights/forum_35246987052439_combining-trade_when-with-volati
item_id: 35246987052439
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# Combining trade_when with Volatility Filters

## Observations
- [summary] I experimented with restricting positions to only high-volatility periods using trade_when(ts_std_dev(price,60)>threshold, signal, NaN). The results were mixed — Sharpe improved, but turnover got very uneven. It seemed like volatility filtering worked better when paired with fundamentals than with momentum. Still, it felt like a creative way to make signals adaptive.
👉 Have you found success using trade_when for conditional exposure?
- [code_template] `trade_when(ts_std_dev(price,60)>threshold, signal, NaN)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
