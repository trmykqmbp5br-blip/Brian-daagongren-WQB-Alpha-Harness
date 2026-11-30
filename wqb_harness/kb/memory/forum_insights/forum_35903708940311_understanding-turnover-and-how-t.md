---
title: "Understanding Turnover and how to fix it"
type: forum_insight
permalink: memory/forum_insights/forum_35903708940311_understanding-turnover-and-how-t
item_id: 35903708940311
votes: 0
tags: [forum, high_turnover]
---

# Understanding Turnover and how to fix it

## Observations
- [summary] Turnover measures how often an alpha trades — it’s the ratio of value traded to book size. A high turnover means frequent trading and higher transaction costs, while a lower turnover indicates a steadier, more cost-efficient strategy. On WorldQuant BRAIN, the recommended turnover range is 1% to 70%, ensuring the alpha is active enough to capture opportunities but not overtrading.

You can reduce turnover in several ways:

Decay setting – Averages the alpha signal over a chosen time window using linear decay. This smooths out short-term fluctuations and helps reduce unnecessary trades. However, setting decay too high can overly dampen the signal and reduce its responsiveness.

hump(x, hump=0.01) – Limits how frequently and how much the alpha value changes. If today’s change is smaller than a defined threshold, the output stays the same as yesterday’s. If it exceeds the limit, the output moves only partway toward the new value. This operator helps reduce both turnover and drawdown.

trade_when(x, y, z) – Updates the alpha only when certain trade conditions are met and holds previous values otherwise. It can also close positions (set them to NaN) under exit conditions. This operator helps lower correlation and turnover by filtering when trades occur.

In short, maintaining a balanced turnover and using tools like decay, hump(), and trade_when() effectively can make your alpha more stable, cost-efficient, and robust in simulation and live trading.
- [code_template] `hump(x, hump=0.01)`
- [code_template] `trade_when(x, y, z)`
- [code_template] `hump(), and trade_when()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
