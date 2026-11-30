---
title: "Question on using backfill in Alpha construction"
type: forum_insight
permalink: memory/forum_insights/forum_35350800231319_question-on-using-backfill-in-al
item_id: 35350800231319
votes: 0
tags: [forum, general]
---

# Question on using backfill in Alpha construction

## Observations
- [summary] Sometimes the coverage of a dataset is small, and community suggest using ts_backfill(), or group_backfill() to expand coverage.

But I’m wondering how can backfill really help if the data just isn’t there in the first place? Wouldn’t that just end up adding noise? Or is the idea more about smoothing gaps in data that’s intermittent (like when fields update infrequently) rather than filling complete absences?

Curious how others approach this tradeoff between better coverage and the risk of introducing noise.
- [code_template] `ts_backfill(), or group_backfill()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
