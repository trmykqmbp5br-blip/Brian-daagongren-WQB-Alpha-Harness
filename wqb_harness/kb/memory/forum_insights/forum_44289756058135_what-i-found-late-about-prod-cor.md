---
title: "what i found late about prod correlation."
type: forum_insight
permalink: memory/forum_insights/forum_44289756058135_what-i-found-late-about-prod-cor
item_id: 44289756058135
votes: 0
tags: [forum, general]
---

# what i found late about prod correlation.

## Observations
- [summary] 1. Change the underlying hypothesis

Changing lookback periods, decay values, or operator counts may not materially reduce correlation if the alpha still relies on the same economic mechanism.

For example, instead of generating several signals from price momentum, explore fundamentally different sources of information, such as analyst expectations, options activity, sentiment, or fundamental data.

2. Explore less-crowded datasets

Investigate datasets with fewer users or strong Value scores, while checking their coverage, data quality, and economic relevance. A less frequently used dataset c
- [code_template] `ts_corr(signal_a, signal_b, 60)`
- [code_template] `rank(signal_a + signal_b)`
- [code_template] `rank(signal_a) + rank(signal_b)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
