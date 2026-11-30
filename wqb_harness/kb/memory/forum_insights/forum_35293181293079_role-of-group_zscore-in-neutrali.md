---
title: "Role of group_zscore in Neutralization vs Ranking"
type: forum_insight
permalink: memory/forum_insights/forum_35293181293079_role-of-group_zscore-in-neutrali
item_id: 35293181293079
votes: 0
tags: [forum, general]
---

# Role of group_zscore in Neutralization vs Ranking

## Observations
- [summary] We usually apply
`rank`
for cross-sectional comparability. But
`group_zscore(x, group)`
keeps relative magnitude information within groups, unlike rank which fully discards scale. In practice, do you see better out-of-sample stability with group zscores, or is plain
`rank`
still more robust in noisy datasets?
- [code_template] `group_zscore(x, group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
