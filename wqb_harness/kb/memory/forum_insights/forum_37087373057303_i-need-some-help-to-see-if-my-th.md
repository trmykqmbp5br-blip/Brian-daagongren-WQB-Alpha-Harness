---
title: "I need some help to see if my thinking is correct. If not, I hope you can give me some ideas."
type: forum_insight
permalink: memory/forum_insights/forum_37087373057303_i-need-some-help-to-see-if-my-th
item_id: 37087373057303
votes: 0
tags: [forum, high_turnover, concentrated_weight]
---

# I need some help to see if my thinking is correct. If not, I hope you can give me some ideas.

## Observations
- [summary] Let's take the dataset `anl4_afv4_cfps_high` as an example. First, I look at its description, then I try to come up with an alpha, such as `rank(anl4_afv4_cfps_high - delay(anl4_afv4_cfps_high, 20))`（The idea is: will the stock price rise if the most optimistic people revise their expectations upwards?）. Then, what should I do? Should I consider factors related to the region where this dataset is located (e.g., neutralization, truncation, delay in the settings), or should I look at the data in the visualization? If I want to look at the data in the visualization, how do I optimize it, such as by considering coverage, turnover rate, or something else? I need help.
- [code_template] `rank(anl4_afv4_cfps_high - delay(anl4_afv4_cfps_high, 20))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
