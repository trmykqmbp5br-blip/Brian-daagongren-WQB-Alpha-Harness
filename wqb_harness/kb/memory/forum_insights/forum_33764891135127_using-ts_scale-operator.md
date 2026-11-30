---
title: "Using ts_scale operator"
type: forum_insight
permalink: memory/forum_insights/forum_33764891135127_using-ts_scale-operator
item_id: 33764891135127
votes: 0
tags: [forum, general]
---

# Using ts_scale operator

## Observations
- [summary] I'd like to share about the
`ts_scale`
function — a very useful function when comparing current signals with those in the past. While many people often use
`ts_rank`
and
`ts_delta`
,
`ts_scale`
is another powerful tool for enhancing signals and reducing correlation, yet it's not widely adopted.

The standout feature of
`ts_scale`
is its ability to normalize alpha values into a comparable range. If you've ever used Brain Lab, you'll notice that many datasets are highly skewed. One common technique is to apply functions like
`scale`
or
`rank`
, but these can sometimes dampen the signal.
`ts_scale`
allows us to handle this issue right at the stage of comparing stocks.

Syntax:

`ts_scale(x, d, constant = 0)`

`x`
: The variable to be normalized (e.g. stock price, trading volume…)

`d`
: The number of past days to consider

`constant`
: A constant added to the result (default is 0)

Calcu
- [code_template] `ts_scale(x, d, constant = 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
