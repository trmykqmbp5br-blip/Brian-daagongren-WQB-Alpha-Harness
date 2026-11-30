---
title: "Maximize the Operators Used in Tiebreaker Criteria with SuperAlpha."
type: forum_insight
permalink: memory/forum_insights/forum_28755079178391_maximize-the-operators-used-in-t
item_id: 28755079178391
votes: 0
tags: [forum, self_correlation]
---

# Maximize the Operators Used in Tiebreaker Criteria with SuperAlpha.

## Observations
- [summary] You can experiment with a variety of new operators in
combo expression
within
Super Simulation
that you haven't yet used in the Genius program.

For example, a combo expression might look like this:

`stats = generate_stats(alpha); r = stats.{metric}; p = stats.{metric}; max(ts_decay_linear(ts_vector_neut(p, group_mean(p,1,1), 252), 60), 0)`

Using this method, you can increase the total number of
operators used
in the tiebreaker criteria without impacting the other criteria.
- [code_template] `ts_decay_linear(ts_vector_neut(p, group_mean(p,1,1), 252), 60), 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
