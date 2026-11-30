---
title: "Understanding ts_min_diff and ts_max_diff"
type: forum_insight
permalink: memory/forum_insights/forum_37363244652951_understanding-ts_min_diff-and-ts
item_id: 37363244652951
votes: 0
tags: [forum, general]
---

# Understanding ts_min_diff and ts_max_diff

## Observations
- [summary] I’ve been using
`ts_min_diff`
and
`ts_max_diff`
a lot lately, and they’re surprisingly intuitive.

`ts_min_diff(x, n)`
tells you how far the current value is from its recent
low
. When this is small, the series is sitting near its downside extreme — useful for spotting potential rebounds.

`ts_max_diff(x, n)`
shows how far the current value is from its recent
high
. A small value here means the series is holding near highs, often a sign of strength.

I like these because they focus on
extremes rather than averages
, which makes them feel more “real” in noisy markets. Simple operators, but very effective when combined with ranking or volatility filters.
- [code_template] `ts_min_diff(x, n)`
- [code_template] `ts_max_diff(x, n)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
