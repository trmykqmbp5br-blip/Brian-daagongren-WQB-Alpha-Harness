---
title: "Ways to potentially increase returns of an Alpha"
type: forum_insight
permalink: memory/forum_insights/forum_42483947633175_ways-to-potentially-increase-ret
item_id: 42483947633175
votes: 0
tags: [forum, general]
---

# Ways to potentially increase returns of an Alpha

## Observations
- [summary] Strong Alpha performance often comes from refining signals rather than adding complexity.

Here are a few practical techniques that consistently help:

• Boost high-conviction signals after ranking to give your strongest ideas more influence while suppressing weak noise.

• Blend uncorrelated factors like Value, Momentum, Quality, and Sentiment instead of relying on a single dataset.

• Combine different data sources, such as Fundamentals with News or Alternative Data, to uncover signals that individual datasets may miss.

• Improve data quality with proper NaN handling and use liquidity-aware decay—shorter for liquid stocks, longer for illiquid ones.

• Adapt your Alpha to each region. Earnings signals tend to work well in AMER, price-volume dynamics are often stronger in APAC, while macro and currency effects are more important in EMEA.

• Normalize signals with operators like group_rank() and group_zscore() to compare stocks within their peer groups and improve consistency.

• Avoid unnecessary double-standardization. Applying ts_rank() to an already ranked or heavily smoothed signal can remove useful information and significantly reduce performance.

Small improvements in preprocessing, normalization, and factor design often have a bigger impact than adding more operators to an already complex Alpha.
- [code_template] `group_rank() and group_zscore()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
