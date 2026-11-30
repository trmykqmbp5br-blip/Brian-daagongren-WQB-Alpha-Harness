---
title: "Country Neutralization: Expression vs Settings"
type: forum_insight
permalink: memory/forum_insights/forum_35258508911639_country-neutralization-expressi
item_id: 35258508911639
votes: 0
tags: [forum, high_turnover]
---

# Country Neutralization: Expression vs Settings

## Observations
- [summary] I recently experimented with group_neutralize(x, country) inside my expression versus using neutralization='COUNTRY' in settings. Results were broadly similar, but embedding neutralization in the expression allows for layered transformations and partial scaling. I noticed slightly lower turnover when chaining group_neutralize with ts_zscore, which may improve stability in volatile markets. Has anyone quantified the difference in CSAP or turnover systematically for expression-level vs settings-level neutralization?
- [code_template] `group_neutralize(x, country)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
