---
title: "what i found late about prod correlation."
type: forum_insight
permalink: memory/forum_insights/forum_44289756058135_what-i-found-late-about-prod-cor
item_id: 44289756058135
votes: 0
tags: [forum, general]
---

# what i found late about prod correlation.

## Observations
- [summary] 1. Change the underlying hypothesis

Changing lookback periods, decay values, or operator counts may not materially reduce correlation if the alpha still relies on the same economic mechanism.

For example, instead of generating several signals from price momentum, explore fundamentally different sources of information, such as analyst expectations, options activity, sentiment, or fundamental data.

2. Explore less-crowded datasets

Investigate datasets with fewer users or strong Value scores, while checking their coverage, data quality, and economic relevance. A less frequently used dataset can provide a more distinctive signal, but low usage alone does not guarantee low production correlation or better performance.

3. Transform information differently

Operators such as
`ts_corr`
and
`ts_decay_exp_window`
can help capture relationships or temporal patterns that conventional transformations may overlook.

For example:

`ts_corr(signal_a, signal_b, 60)`

This measures the rolling relationship between two signals over 60 periods. It changes the information being measured rather than simply changing a ranking parameter.

4. Combine signals before ranking

Instead of ranking each input independently and then combining the ranks, consider combining appropriately normalized signals first and ranking the resulting composite.

Conceptually:

`rank(signal_a + signal_b)`

versus:

`rank(signal_a) + rank(signal_b)`

These expressions can produce different cross-sectional orderings and exposures. The better approach depends on the data distributions, signal scales, and intended hypothesis.

5. Apply appropriate neutralization

Subindustry neutralization can reduce shared exposure to su
- [code_template] `ts_corr(signal_a, signal_b, 60)`
- [code_template] `rank(signal_a + signal_b)`
- [code_template] `rank(signal_a) + rank(signal_b)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
