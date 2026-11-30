---
title: "[Alpha Template] How do you utilize different periods of estimation"
type: forum_insight
permalink: memory/forum_insights/forum_27963407565975_-alpha-template-how-do-you-util
item_id: 27963407565975
votes: 0
tags: [forum, general]
---

# [Alpha Template] How do you utilize different periods of estimation

## Observations
- [summary] Hello everyone! 👋

Today, you are diving into how to use the
term structure
within common analyst datasets to uncover potential Alpha signals. When you examine datasets like
`analyst14`
and
`analyst15`
, you'll notice they exhibit term structures across various fields. For instance, if you explore
`anl14_mean_eps`
, you'll find multiple fields sharing the same prefix but differing in their time horizons, such as
`fp1`
,
`fp2`
, …,
`fy1`
,
`fy2`
, etc.

🔍
Understanding the Time Horizons:

`fp1`
: Represents the upcoming quarter.

`fy1`
: Represents the upcoming year.

These different suffixes indicate their respective time horizons, allowing you to derive estimated growth differences across many periods.

📊 Sample Template

One potential template you can use is:

group_zscore(subtract(group_zscore(anl14_mean_eps_<period1>, industry), group_zscore(anl14_mean_eps_<period2>, industry)), industry)

This template captures the
sector-normalized difference
between the average estimates in
Period one
and
Period two
. Building on the previous templates, you can extend this further:

<group_compare_op_1>(<diff_op>(<group_compare_op_2>(anl14_mean_eps_<period1>, <group_2>), <group_compare_op_3>(anl14_mean_eps_<period2>, <group_3>)), <group_1>)

✨
Key Points:

The prefix
`anl14_mean_eps_`
is kept to ensure that comparisons are made between comparable m
- [code_template] `group_zscore(subtract(group_zscore(anl14_mean_eps_<period1>, industry), group_zscore(anl14_mean_eps_<period2>, industry)), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
