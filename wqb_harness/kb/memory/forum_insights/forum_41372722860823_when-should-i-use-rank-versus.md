---
title: "When should I use rank() versus zscore() in alpha construction?"
type: forum_insight
permalink: memory/forum_insights/forum_41372722860823_when-should-i-use-rank-versus
item_id: 41372722860823
votes: 0
tags: [forum, high_turnover]
---

# When should I use rank() versus zscore() in alpha construction?

## Observations
- [summary] Hello everyone,

I am trying to understand the practical differences between
`rank()`
and
`zscore()`
when constructing alphas.

My understanding is:

`rank()`
focuses on the relative ordering of securities.

`zscore()`
preserves information about how far a value is from the mean.

I would like to know:

In what situations do you prefer
`rank()`
over
`zscore()`
?

Are there specific market conditions where one consistently performs better?

How does the choice affect alpha robustness and turnover?

Do experienced researchers start with z-score signals and then rank them, or treat them as separate approaches?

I would appreciate any practical examples or insights from your research experience.
- [code_template] `rank() versus zscore()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
