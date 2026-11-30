---
title: "Alpha Templates You Can Try"
type: forum_insight
permalink: memory/forum_insights/forum_36263361351831_alpha-templates-you-can-try
item_id: 36263361351831
votes: 0
tags: [forum, general]
---

# Alpha Templates You Can Try

## Observations
- [summary] This alpha creates groups based on market capitalization and measures risk using the volatility of analyst estimates.
It then combines risk-adjusted price strength (from option highs relative to close prices) and neutralizes by group to ensure balanced exposure.

`1.group = bucket(rank(cap),range='0.1,1,0.1'); risk = rank(-ts_av_diff(vec_min( {Analyst Std} ),360)); alpha=rank((1-risk)*group_rank(ts_scale(vec_max( {OptionHighPrice} )/close,120),industry)); group_neutralize(ts_mean(alpha,2),group) 2.`

`my_group = market; my_group2 = bucket(rank(cap),range='0,1,0.1'); alpha=rank(group_rank(ts_decay_linear(volume/ts_sum(volume,252),10),my_group)*group_rank(ts_rank(vec_avg ( { Fundamental } ) ),my_group)*group_rank(-ts_delta(close,5),my_group)); trade_when(volume>adv20,group_neutralize(alpha,my_group2),-1)`
- [code_template] `bucket(rank(cap),range='0.1,1,0.1')`
- [code_template] `rank(-ts_av_diff(vec_min( {Analyst Std} ),360))`
- [code_template] `rank((1-risk)*group_rank(ts_scale(vec_max( {OptionHighPrice} )/close,120),industry))`
- [code_template] `group_neutralize(ts_mean(alpha,2),group)`
- [code_template] `bucket(rank(cap),range='0,1,0.1')`
- [code_template] `rank(group_rank(ts_decay_linear(volume/ts_sum(volume,252),10),my_group)*group_rank(ts_rank(vec_avg ( { Fundamental } ) ),my_group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
