---
title: "Alpha Generation"
type: forum_insight
permalink: memory/forum_insights/forum_22817159463703_alpha-generation
item_id: 22817159463703
votes: 0
tags: [forum, high_turnover, low_fitness, self_correlation]
---

# Alpha Generation

## Observations
- [summary] Any help will be appreciated! I'm trying to build my first alpha, but nothing has worked until now. Here are some of the current ideas that I came up with:

signal = abs(ts_mean(close, 10)/ ts_mean(close, 200) - 1); -signal * sign(returns);

I need to improve two IS testing Status:

Fitness
of
0,48
is below cutoff of
1

Turnover
of
85,59%
is above cutoff of
70%

And have a pending one too:

Self-correlation check pending.
- [code_template] `ts_mean(close, 10)/ ts_mean(close, 200) - 1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
