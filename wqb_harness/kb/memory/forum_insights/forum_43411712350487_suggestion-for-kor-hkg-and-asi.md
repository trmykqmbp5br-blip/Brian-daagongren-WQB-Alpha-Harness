---
title: "Suggestion for KOR, HKG and ASI Regions"
type: forum_insight
permalink: memory/forum_insights/forum_43411712350487_suggestion-for-kor-hkg-and-asi
item_id: 43411712350487
votes: 0
tags: [forum, general]
---

# Suggestion for KOR, HKG and ASI Regions

## Observations
- [summary] I would like to suggest making it easier for researchers to reuse ideas across
KOR, HKG, and other ASI regions
. These regions appear to share many datafields, although the
economic rationale behind using those fields may be different
depending on the market.

Because of this overlap, researchers may be able to generate similar alpha structures across different regions. A shared view of compatible datafields could make it easier to identify these opportunities and adapt an idea to a different economic environment.

I also think
shareable alpha templates
could make alpha research much easier. Instead of sharing exact datafields, researchers could share the structure or logic of an alpha and allow others to insert their own datafields, lookbacks, and operators.

For example, a general template could be:

`rank(ts_rank(DATAFIELD, LOOKBACK))`

Another template could be:

`group_neutralize(rank(DATAFIELD), GROUP)`

Researchers could then select suitable datafields based on their own economic rationale and region.

This could also work well with the
current PowerPool system
. Researchers could use shared templates to generate more diversified alpha ideas across regions rather than repeatedly relying on similar structures. More diversified and robust alphas could potentially help researchers improve their PowerPool results and progress through the ranks, for example from
Gold to Expert and eventually toward Grandmaster

The important point is that
the same datafield or template does not necessarily have the same economic interpretation across regions
. Researchers should still provide and validate the economic rationale for the datafield they choose. The template would simply provide a research framework, while the researcher would be responsible for developing and testing the actual hypothesis.</
- [code_template] `rank(ts_rank(DATAFIELD, LOOKBACK))`
- [code_template] `group_neutralize(rank(DATAFIELD), GROUP)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
