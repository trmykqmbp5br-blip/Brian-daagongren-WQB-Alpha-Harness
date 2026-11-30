---
title: "Hello, I'm stuck"
type: forum_insight
permalink: memory/forum_insights/forum_39870189695383_hello-i-m-stuck
item_id: 39870189695383
votes: 0
tags: [forum, concentrated_weight]
---

# Hello, I'm stuck

## Observations
- [summary] I am a beginner and I have spent over one week iterating and trying to make this alpha submittable:

iv_difference =implied_volatility_call_60 - implied_volatility_put_60;

cap_group = bucket(rank(historical_volatility_120), range="0.1,1,0.1");

group_neutralize(iv_difference,cap_group)
Settings used: USA, D1, TOP3000, Industry, Decay 4, Truncation 0.03
The error:
"Weight is too strongly concentrated or too few instruments are assigned weight"
What I've already tried (ts_backfill, rank, winsorize, different truncation values).
Any expert Quant who can kindly help with suggestions on how I can fix this. I would really appreciate.
- [code_template] `bucket(rank(historical_volatility_120), range="0.1,1,0.1")`
- [code_template] `group_neutralize(iv_difference,cap_group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
