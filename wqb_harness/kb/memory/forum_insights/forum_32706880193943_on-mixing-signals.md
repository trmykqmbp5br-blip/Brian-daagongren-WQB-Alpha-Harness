---
title: "On Mixing Signals"
type: forum_insight
permalink: memory/forum_insights/forum_32706880193943_on-mixing-signals
item_id: 32706880193943
votes: 0
tags: [forum, general]
---

# On Mixing Signals

## Observations
- [summary] On Mixing Signals

Introduction

Mixing signals is a common approach used in alpha modeling, where multiple weak individual signals are combined into one. However, caution is required when mixing signals at the Regular Alpha (not SuperAlpha) level. This section explains why mixing signals can be problematic, focusing on three key aspects.

1.
Why Mixing Signals Is Not Allowed

a.
Unit or Scale Handling

The importance of
Unit Handling
has been emphasized multiple times in webinars, and the BRAIN platform issues warning messages when Fast Expressions involve data fields with mismatched units.

Bad Example of Unit Handling

`alpha = returns + volume;
alpha`

Returns
: Calculated as
`(price(t) - price(t-1)) / price(t-1)`
and expressed in dollar units.

Volume
: Represented in the number of shares.

Combining signals or data fields with mismatched units without any
economic rationale
can be risky. For example, while
`close * sharesout = cap`
has a logical explanation, the above example does not.

Scale Handling

Scale handling is equally important. Consider two alpha expressions:

`alpha1 = -ts_delta(close, 5)
alpha2 = -rank(ts_delta(close, 5))
alpha1 + alpha2`

Alpha1
: Represents the 5-day time-series change in closing prices, with a wide range of possible values.

Alpha2
: Applies
`rank()`
to Alpha1, limiting its values to a range between 0 and 1.

In this case,
Alpha1
dominates the overall alpha expression, while
Alpha2
has negligible influence due to its limited scale.

b.
Garbage In, Garbage Out

Even if units are matc
- [code_template] `ts_delta(close, 5)`
- [code_template] `rank(ts_delta(close, 5))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
