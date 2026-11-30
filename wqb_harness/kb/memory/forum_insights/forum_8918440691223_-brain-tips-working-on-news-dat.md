---
title: "[BRAIN TIPS] Working on news datasets"
type: forum_insight
permalink: memory/forum_insights/forum_8918440691223_-brain-tips-working-on-news-dat
item_id: 8918440691223
votes: 0
tags: [forum, general]
---

# [BRAIN TIPS] Working on news datasets

## Observations
- [summary] A simple idea while working on a news dataset could be as follows:
Event Detection:
For a particular stock, identify the day on which news related to that stock is occurring (you can do this by checking NaN and non-NaN values).
Assignment:
Once the related event found in the news information is identified, the position for that stock can be taken as the effect on the percentage change in the stock’s price because of the news.
Holding the position:
For the remaining days, you can simply hold the position that you have assigned.
Following the above steps an alpha could be: trade_when(news_tot_ticks, news_pct_5_min,-1)
Scope of Improvement:
In this case, the improvement can be done at all three levels.
The event detection can be done through various other ways as well, and different detection methods can change your alpha expression significantly. You can think of some other ways of assignment by looking at the news data fields in the Learn section. Also, instead of just holding the alpha, you can improve the alpha performance by setting thresholds or decaying the alpha. All insights or improvements are welcome!
- [code_template] `trade_when(news_tot_ticks, news_pct_5_min,-1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
