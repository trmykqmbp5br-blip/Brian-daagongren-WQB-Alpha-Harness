---
title: "ts_triple_corr(x, y, z, d)"
type: forum_insight
permalink: memory/forum_insights/forum_35424612033047_ts_triple_corr-x-y-z-d
item_id: 35424612033047
votes: 0
tags: [forum, general]
---

# ts_triple_corr(x, y, z, d)

## Observations
- [summary] The function
`ts_triple_corr(x, y, z, d)`
is a
time-series triple correlation
function used in
alpha research
at WorldQuant. It is part of the company's internal toolkit for developing and testing
quantitative trading signals (alphas)
. Let’s break it down in the context of WorldQuant’s workflow.

Function Breakdown:
`ts_triple_corr(x, y, z, d)`

`x`
,
`y`
,
`z`
: These are
time-series inputs
, usually signals or features like returns, volume, volatility, etc., computed for each stock over time.

`d`
: This is the
lookback window
— the number of days over which the triple correlation is computed.

Purpose and Usage in WorldQuant

`ts_triple_corr(x, y, z,`
- [code_template] `ts_triple_corr(x, y, z, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
