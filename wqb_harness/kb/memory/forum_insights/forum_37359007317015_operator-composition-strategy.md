---
title: "Operator Composition Strategy – Nested vs. Sequential"
type: forum_insight
permalink: memory/forum_insights/forum_37359007317015_operator-composition-strategy
item_id: 37359007317015
votes: 0
tags: [forum, general]
---

# Operator Composition Strategy – Nested vs. Sequential

## Observations
- [summary] When building complex alphas, do you prefer deeply nested operations like
`rank(ts_delta(ts_mean(...)))`
or flatter sequential transformations?

I find nested structures more expressive but harder to debug and interpret. Sequential approaches feel more modular but sometimes miss subtle interactions
- [code_template] `rank(ts_delta(ts_mean(...)))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
