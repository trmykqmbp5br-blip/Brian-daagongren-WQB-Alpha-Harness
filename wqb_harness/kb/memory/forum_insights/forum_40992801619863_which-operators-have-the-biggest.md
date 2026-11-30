---
title: "Which Operators Have the Biggest Impact on Turnover Reduction?"
type: forum_insight
permalink: memory/forum_insights/forum_40992801619863_which-operators-have-the-biggest
item_id: 40992801619863
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# Which Operators Have the Biggest Impact on Turnover Reduction?

## Observations
- [summary] LEARN TO USE OPERATORS SUCH AS HUMP, TS_TARGET_TVR_DECAY AND TS_MEAN

I've been researching ways to lower turnover without significantly degrading alpha quality, and I've found that different operators can have very different impacts depending on the dataset and signal structure.

Some operators I've experimented with include:

`ts_target_tvr_decay(signal, target_tvr=0.2)`

`hump(signal)`

`kth_element(signal, 60, k=1)`

`ts_mean(signal, 5)`

`ts_decay_exp_window(signal, 30)`

In some cases,
`kth_element()`
and
`hump()`
seem effective at filtering short-term noise, while
`ts_target_tvr_decay()`
directly controls trading activity. Smoothing operators such as
`ts_mean()`
and
`ts_decay_exp_window()`
can also help, although they sometimes reduce responsiveness.

A few questions for the community:

Which operators have given you the largest turnover reductions while preserving Sharpe and Fitness?

Do you prefer explicit turnover controls (
`ts_target_tvr_decay`
) or indirect methods such as smoothing and ranking?

Have you found certain operators to work better on analyst, fundamental, model, or alternative datasets?

How do you balance turnover reduction against signal decay and loss of predictive power?

I'm interested in hearing what approaches researchers have found most robust across different alpha categories and market regimes.
- [code_template] `ts_target_tvr_decay(signal, target_tvr=0.2)`
- [code_template] `hump(signal)`
- [code_template] `ts_mean(signal, 5)`
- [code_template] `ts_decay_exp_window(signal, 30)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
