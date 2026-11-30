---
title: "Genius tie-breakers: what counts as an 'operator' (it's more than you think)"
type: forum_insight
permalink: memory/forum_insights/forum_43934121499031_genius-tie-breakers-what-counts
item_id: 43934121499031
votes: 0
tags: [forum, general]
---

# Genius tie-breakers: what counts as an "operator" (it's more than you think)

## Observations
- [summary] Going into Q4 I wanted to know exactly how the per-Alpha operator and field averages are counted, since lower is better for both. I compared my own submissions against my leaderboard row until the numbers matched exactly. Here is what I found, in case it saves someone else the effort:

Infix arithmetic counts.
`a - b`
is a
`subtract`
and
`a / b`
is a
`divide`
. A unary minus counts as its own operator (
`reverse`
).

`ts_backfill`
and
`group_backfill`
are
not
counted (the Genius page says so too).

Grouping keys (industry, sector, market…) are not counted as fields.

The common NaN guard
`if_else(is_nan(x), …)`
costs
two
operators. Filling gaps with
`ts_backfill`
keeps the same behaviour for zero operators.

The averages cover every regular Alpha submitted in the quarter, decommissioned ones included. SuperAlphas are excluded.

The practical lesson: a "simple" Alpha with a NaN guard and a sign flip can quietly cost 3–4 operators. Write the idea first, then strip every operator that doesn't carry it.

Has anyone found something else that counts (or doesn't) that surprised them?
- [code_template] `if_else(is_nan(x), …)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
