---
title: "How I Evaluate a New Data Field in 30 Minutes......."
type: forum_insight
permalink: memory/forum_insights/forum_41254709122839_how-i-evaluate-a-new-data-field
item_id: 41254709122839
votes: 0
tags: [forum, general]
---

# How I Evaluate a New Data Field in 30 Minutes.......

## Observations
- [summary] One mistake I made early in my research was trying to build an alpha immediately after discovering a new data field.

I'd spend hours experimenting with operators, lookbacks, and combinations before even knowing whether the field contained useful information.

Now I follow a much simpler process.

When I encounter a new field, my goal for the first 30 minutes is not to build an alpha—it's to decide whether the field deserves further research.

Here's the checklist I typically use:

1. Check Coverage First

Before anything else, I want to know how much usable data exists.

A field may look interesting, but if coverage is inconsistent across regions, sectors, or time periods, it can create more problems than opportunities.

I've learned that many promising ideas fail because the underlying data is sparse rather than because the signal itself is weak.

2. Test the Raw Signal

My first alpha is usually very simple:

rank(field)

rank(ts_zscore(field,n))

rank(ts_delta(field, n))

Nothing fancy.

The purpose is to understand whether the field contains directional information on its own. If a raw signal shows no signs of predictive power, adding ten more operators rarely fixes the problem.

3. Look for Economic Intuition

I always ask myself:

"What market behavior could make this field predictive?"

Sometimes I find a strong intuition immediately. Other times I realize I'm trying to force a signal simply because the field is available.

The best research ideas are usually supported by a believable economic story.

4. Check Correlation With Existing Ideas

A field can produce good performance while still being highly correlated with factors I already use.

Whenever possible, I try to understand whether the field is providing genuinely new information or simply another version of value, mom
- [code_template] `rank(field)`
- [code_template] `rank(ts_zscore(field,n))`
- [code_template] `rank(ts_delta(field, n))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
