---
title: "⚙️ vector_neut Is Now Available to All Consultants"
type: forum_insight
permalink: memory/forum_insights/forum_43554798706839_-vector_neut-is-now-available
item_id: 43554798706839
votes: 0
tags: [forum, self_correlation]
---

# ⚙️ vector_neut Is Now Available to All Consultants

## Observations
- [summary] The
`vector_neut`
operator is now available to all Consultants
. The operator takes two inputs,
`vector_neut(x, y)`
, and removes from
`x`
the component that projects onto
`y`
, leaving an output that is
orthogonal to
`y`

In Alpha research, this makes it interesting as a way of removing exposure to another signal directly inside the expression. Since the resulting signal is orthogonal to the second input, the operator may also help with
reducing correlation
, depending on the neutralization being used.

This opens up quite a few experiments, for example, taking a signal that performs well but carries exposure to another common signal and trying to isolate the part that is independent of it.
- [code_template] `vector_neut(x, y)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
