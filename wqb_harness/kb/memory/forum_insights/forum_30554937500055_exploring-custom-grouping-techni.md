---
title: "Exploring Custom Grouping Techniques: Cartesian Product and Bucketing"
type: forum_insight
permalink: memory/forum_insights/forum_30554937500055_exploring-custom-grouping-techni
item_id: 30554937500055
votes: 0
tags: [forum, general]
---

# Exploring Custom Grouping Techniques: Cartesian Product and Bucketing

## Observations
- [summary] Custom grouping techniques can help us segment data more efficiently and derive deeper insights. Two common methods I’ve been working with recently are the
cartesian product
and
bucketing
techniques. Here’s a brief look at how they work:

Cartesian Product: group_cartesian_product(country, industry)

This technique creates all possible combinations between different countries and industries, allowing for a more granular analysis across regions and sectors. For example, analyzing stock performance in specific industry-country combinations can reveal unique opportunities or risks that might be overlooked in broader aggregations.

Bucketing: bucket(rank(volume), range="0.1,1,0.1")

Bucketing allows you to segment a continuous variable into discrete ranges. In this example, stock volumes are ranked, and then divided into buckets of 0.1 (e.g., 0.1–0.2, 0.2–0.3, etc.). This helps in analyzing stocks based on their relative trading volumes and understanding their behavior in different volume ranges.

Has anyone used similar custom grouping techniques or have any examples of applying cartesian products or bucketing in their own models? I’d love to hear about how you’ve approached segmentation, especially with other financial or alternative datasets.

Looking forward to your ideas and experiences!
- [code_template] `group_cartesian_product(country, industry)`
- [code_template] `bucket(rank(volume), range="0.1,1,0.1")`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
