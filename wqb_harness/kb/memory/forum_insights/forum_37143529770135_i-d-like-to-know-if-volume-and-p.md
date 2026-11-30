---
title: "I'd like to know if volume and price should be handled at the beginning or at the end?"
type: forum_insight
permalink: memory/forum_insights/forum_37143529770135_i-d-like-to-know-if-volume-and-p
item_id: 37143529770135
votes: 0
tags: [forum, general]
---

# I'd like to know if volume and price should be handled at the beginning or at the end?

## Observations
- [summary] I have two addition methods for the same dataset. I want to know if the two data points have different units, should we first equalize them and then add them, or add them directly? For example, should we use rank(a) + rank(b) or rank(a + b)? Also, I've thought of rank, zscore, and scale as operators for quantity and price. Are there any others?
- [code_template] `rank(a) + rank(b) or rank(a + b)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
