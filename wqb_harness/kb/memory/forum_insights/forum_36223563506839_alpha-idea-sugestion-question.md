---
title: "ALPHA IDEA SUGESTION QUESTION"
type: forum_insight
permalink: memory/forum_insights/forum_36223563506839_alpha-idea-sugestion-question
item_id: 36223563506839
votes: 0
tags: [forum, general]
---

# ALPHA IDEA SUGESTION QUESTION

## Observations
- [summary] I understand that BRAIN alphas are typically evaluated on
daily data and longer horizons
, not tick-level signals. However, I’m curious whether it’s valid to
translate the logic of scalping
into a research alpha — for example, by modeling intraday behavior with daily fields like
`vwap`
,
`open`
, and
`close`
, or using operators such as
`ts_rank(vwap/close, N)`
or
`ts_delta(close, 1)`
to approximate micro-momentum.

Is it right and acceptable to build scalping strategies like,,,momentum scalping, mean-reversion (fade) scalping, VWAP or micro-VWAP reversion,news or event-reaction scalping and more in alpha creation?
- [code_template] `ts_rank(vwap/close, N)`
- [code_template] `ts_delta(close, 1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
