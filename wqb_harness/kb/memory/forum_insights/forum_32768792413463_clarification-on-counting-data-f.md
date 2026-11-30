---
title: "Clarification on Counting Data Fields in Genius Alphas"
type: forum_insight
permalink: memory/forum_insights/forum_32768792413463_clarification-on-counting-data-f
item_id: 32768792413463
votes: 0
tags: [forum, general]
---

# Clarification on Counting Data Fields in Genius Alphas

## Observations
- [summary] Hi everyone,
I’m looking for clarification on how the number of data fields used in an alpha is counted under the Genius program.

If an alpha expression references multiple instances of the same data field, do they all get counted individually, or is a repeated field only counted once? For example, if I use
`rank(datafield1) + ts_delay(datafield1, 10)`
, does
`datafield1`
count as 1 field or 2 fields in this case?

Understanding this is important for managing the "fields per alpha" constraint when optimizing submissions. Any official guidance or community insights would be really appreciated.

Thanks in advance!
- [code_template] `rank(datafield1) + ts_delay(datafield1, 10)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
