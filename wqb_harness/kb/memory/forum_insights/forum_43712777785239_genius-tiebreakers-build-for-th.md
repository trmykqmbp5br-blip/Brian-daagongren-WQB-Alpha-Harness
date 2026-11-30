---
title: "Genius tiebreakers: build for them from alpha #1, not in week 12"
type: forum_insight
permalink: memory/forum_insights/forum_43712777785239_genius-tiebreakers-build-for-th
item_id: 43712777785239
votes: 0
tags: [forum, concentrated_weight]
---

# Genius tiebreakers: build for them from alpha #1, not in week 12

## Observations
- [summary] I've reached Grandmaster eligibility twice and lost on tiebreakers both times. So this quarter I rebuilt my process around them. Here's what I changed, in case it saves someone else the same lesson.

1. Read what actually counts. The tiebreaker is a sum of ranks across avg operators per alpha (lower is better), avg fields per alpha (lower), total distinct operators (higher), total distinct fields (higher), max sim streak, and community. Every metric has equal weight, so a weak one can't be fixed by being great at another.

2. ts_backfill and group_backfill are free. They don't count as operators. rank(ts_backfill(x, 60)) is 1 operator and 1 field. Backfill as much as you want.

3. Grouping fields count as fields. industry, sector, country, exchange etc. inside an expression add to your field count. Put neutralization in the settings, not in group_rank(x, industry). Same idea, one less field.

4. One field per alpha, two only when you mean it. The only good reason for a second field is to pair two pyramid categories, since one alpha can count toward 2 categories (3+ counts for zero). Otherwise keep it to one.

5. Rotate the head operator, not the pile of operators. Instead of stacking 5 operators on one alpha, use rank on one, ts_rank on the next, zscore on another, then ts_delta, ts_mean. Per-alpha counts stay low while total distinct operators climbs.

6. Beat prod corr with change, not complexity. When a level signal is too correlated, a 60-90 day change of the same field, or level plus change, often drops prod corr without adding a field.

7. Crowding is a signal, but don't chase zero. Datasets with few alphas pass prod corr more easily. Datasets with zero alphas are often empty for a reason. Probe quickly and move on.

8. Protect the streak. One sim a day, weekends included. You get one Streak Freeze p
- [code_template] `rank(ts_backfill(x, 60))`
- [code_template] `group_rank(x, industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
