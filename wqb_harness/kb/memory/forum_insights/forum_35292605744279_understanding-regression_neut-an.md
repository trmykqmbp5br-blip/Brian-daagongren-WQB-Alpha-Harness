---
title: "Understanding regression_neut and regression_proj in Alpha Research"
type: forum_insight
permalink: memory/forum_insights/forum_35292605744279_understanding-regression_neut-an
item_id: 35292605744279
votes: 0
tags: [forum, general]
---

# Understanding regression_neut and regression_proj in Alpha Research

## Observations
- [summary] Regression-based operators are essential tools for isolating or quantifying relationships between signals and risk factors.

`regression_neut(y, x)`

Removes the component of
`y`
that is explained by
`x`
via linear regression.

Useful for
neutralizing an alpha signal against known factors or exposures

Example:
`regression_neut(alpha_signal, mdl110_score)`
ensures the alpha is independent of style factors.

`regression_proj(y, x)`

Projects
`y`
onto
`x`
using linear regression, capturing the portion of
`y`
that is
explained by
`x`

Useful for
quantifying factor exposure or dependency
- [code_template] `regression_proj(y, x)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
