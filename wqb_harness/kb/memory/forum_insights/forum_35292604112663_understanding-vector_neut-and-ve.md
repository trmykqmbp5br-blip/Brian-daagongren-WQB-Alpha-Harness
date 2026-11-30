---
title: "Understanding vector_neut and vector_proj Operators in Alpha Research"
type: forum_insight
permalink: memory/forum_insights/forum_35292604112663_understanding-vector_neut-and-ve
item_id: 35292604112663
votes: 0
tags: [forum, self_correlation]
---

# Understanding vector_neut and vector_proj Operators in Alpha Research

## Observations
- [summary] Vector-based operators are powerful tools in alpha research for handling relationships between multiple features and removing unwanted exposures. Two commonly used operators are
`vector_neut`
and
`vector_proj`

`vector_neut(x, y)`

Removes the component of vector
`x`
that is
aligned with vector
`y`
, effectively neutralizing
`x`
with respect to
`y`

Commonly used to
remove factor or style exposures
from an alpha signal.

Example:
`vector_neut(alpha_signal, mdl110_score)`
ensures your alpha is neutral to known style factor exposures.

`vector_proj(x, y)`

Projects vector
`x`
onto vector
`y`
, measuring the part of
`x`
that is
- [code_template] `vector_neut(x, y)`
- [code_template] `vector_neut(alpha_signal, mdl110_score)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
