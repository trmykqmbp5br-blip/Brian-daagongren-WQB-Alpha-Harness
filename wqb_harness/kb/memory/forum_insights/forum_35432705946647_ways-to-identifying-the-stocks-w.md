---
title: "Ways to Identifying the stocks with the lowest Trust?"
type: forum_insight
permalink: memory/forum_insights/forum_35432705946647_ways-to-identifying-the-stocks-w
item_id: 35432705946647
votes: 0
tags: [forum, concentrated_weight]
---

# Ways to Identifying the stocks with the lowest Trust?

## Observations
- [summary] To write expressions for conditions such as identifying stocks with the lowest Trust or screening companies with the highest Fear or Anger using the Socialmedia15 (Sentiment Indicators) dataset, you can use conditional operators like
`if_else.`

Here’s how you can do it:

Identifying Stocks with the Lowest Trust:

You can use the
`rank`
operator to rank the Trust values and then use the
`if_else`
operator to filter out the stocks with the lowest Trust values.

`if_else(rank(snt_social_trust) < 0.1, -1, 0)`

This expression assigns a weight of -1 to the stocks with the lowest 10% Trust values and 0 to others.

Screening Companies with the Highest Fear:

Similarly, you can rank the Fear values and use the
`if_else`
operator to filter out the stocks with the highest Fear values.

`if_else(rank(snt_social_fear) > 0.9, 1, 0)`

This expression assigns a weight of 1 to the stocks with the highest 10% Fear values and 0 to others.

Screening Companies with the Highest Anger:

You can rank the Anger values and use the
`if_else`
operator to filter out the stocks with the highest Anger values.

`if_else(rank(snt_social_anger) > 0.9, 1, 0)`

This expression assigns a weight of 1 to the stocks with the highest 10% Anger values and 0 to others.

These expressions use the
`rank`
operator to rank the sentiment values and the
`if_else`
operator to apply the conditions. Adjust the threshold values (e.g., 0.1, 0.9) as needed for your specific requirements.
- [code_template] `if_else(rank(snt_social_trust) < 0.1, -1, 0)`
- [code_template] `if_else(rank(snt_social_fear) > 0.9, 1, 0)`
- [code_template] `if_else(rank(snt_social_anger) > 0.9, 1, 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
