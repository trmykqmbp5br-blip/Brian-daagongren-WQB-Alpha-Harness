---
title: "From Regular Alphas to SuperAlphas (Part 2): Practical Selection & Combo Ideas"
type: forum_insight
permalink: memory/forum_insights/forum_42506891159831_from-regular-alphas-to-superalph
item_id: 42506891159831
votes: 0
tags: [forum, high_turnover, concentrated_weight, self_correlation]
---

# From Regular Alphas to SuperAlphas (Part 2): Practical Selection & Combo Ideas

## Observations
- [summary] In my previous post, I introduced the basics of SuperAlphas. Today, let's go one step further with some practical ideas you can test yourself.

Whether you're currently
Gold
,
Expert
,
Master
or
Grandmaster
, learning SuperAlphas early is a valuable investment. The concepts remain the same—you simply build on them as your Alpha pool grows.

1️⃣ Start with a Simple Selection

Choose Alphas that are stable and diversified.

Example

`turnover < 0.20 && self_correlation <= 0.60`

This selects Alphas with relatively low turnover and low self-correlation.

2️⃣ Keep Your First Combo Simple

For beginners, equal weighting is a perfectly good starting point.

`1`

Simple doesn't mean weak. Equal weighting provides a strong baseline before experimenting with more advanced combinations.

3️⃣ Weight by Information Ratio

Instead of treating every Alpha equally, give more weight to those that have been performing consistently.

`stats = generate_stats(alpha);
ts_ir(stats.returns,250)`

4️⃣ Reward Diversity

Highly correlated Alphas usually contribute similar information. Give more weight to unique ideas.

`stats = generate_stats(alpha);
innerCorr = self_corr(stats.returns,500);
ic = if_else(innerCorr == 1.0,nan,innerCorr);
maxCorr = reduce_max(ic);
1-maxCorr`

5️⃣ Select Simpler Alphas

Simple Alphas often combine better and help avoid SuperAlpha operator-limit warnings.

`turnover < 0.2 &&
operator_count <= 5 &&
self_correlation <= 0.60`

6️⃣ Diversify Your Data Sources

Don't build a SuperAlpha using only one type of idea.

Instead, mix different categories such as:

Analyst
- [code_template] `ts_ir(stats.returns,250)`
- [code_template] `if_else(innerCorr == 1.0,nan,innerCorr)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
