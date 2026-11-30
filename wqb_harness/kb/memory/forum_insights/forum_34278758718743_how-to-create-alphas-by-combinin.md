---
title: "How to Create Alphas by Combining Datasets and Ideas"
type: forum_insight
permalink: memory/forum_insights/forum_34278758718743_how-to-create-alphas-by-combinin
item_id: 34278758718743
votes: 0
tags: [forum, general]
---

# How to Create Alphas by Combining Datasets and Ideas

## Observations
- [summary] Yes — you can absolutely generate new alphas by combining different datasets or transforming fields within the same dataset. Here are several practical approaches:

1. Cross-dataset combinations
Mix fields from two datasets (e.g., fundamentals + price/volume) using basic operations:

Ratio:
`fieldA / fieldB`

Difference:
`fieldA - fieldB`

Cross-product:
`fieldA * rank(fieldB)`

This often uncovers relationships that aren’t obvious when looking at each dataset separately.

2. Transformations within a single dataset
Work deeper with one dataset using functions like:

`rank`
,
`z-score`
,
`decay_linear`

Time-series operators:
`ts_rank`
,
`ts_mean`
,
`ts_stddev`

Example:
`ts_rank(fieldX, 5)`
shows whether today’s value
- [code_template] `rank(fieldB)`
- [code_template] `ts_rank(fieldX, 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
