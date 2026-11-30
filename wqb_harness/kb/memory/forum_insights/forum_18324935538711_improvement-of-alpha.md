---
title: "Improvement of Alpha"
type: forum_insight
permalink: memory/forum_insights/forum_18324935538711_improvement-of-alpha
item_id: 18324935538711
votes: 0
tags: [forum, general]
---

# Improvement of Alpha

## Observations
- [summary] sent_vol = vec_sum(scl12_alltype_buzzvec);

trade_when(rank(sent_vol)>0.95,-zscore(scl12_buzz)*sent_vol,-1)
请问有人知道如何改进这组alpha吗
- [code_template] `vec_sum(scl12_alltype_buzzvec)`
- [code_template] `trade_when(rank(sent_vol)>0.95,-zscore(scl12_buzz)*sent_vol,-1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
