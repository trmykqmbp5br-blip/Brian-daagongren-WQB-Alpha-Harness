---
title: "Using ts_arg_max for News Fields"
type: forum_insight
permalink: memory/forum_insights/forum_35294161314199_using-ts_arg_max-for-news-fields
item_id: 35294161314199
votes: 0
tags: [forum, general]
---

# Using ts_arg_max for News Fields

## Observations
- [summary] ts_arg_max is not just for prices — it can detect when sentiment or volume spikes last peaked. For example, ts_arg_max(news_sentiment, 240) helps measure recency of positive news shocks. Do you find recency signals useful standalone, or only as alpha filters?
- [code_template] `ts_arg_max(news_sentiment, 240)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
