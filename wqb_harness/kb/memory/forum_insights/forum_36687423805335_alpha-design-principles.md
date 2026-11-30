---
title: "Alpha design principles"
type: forum_insight
permalink: memory/forum_insights/forum_36687423805335_alpha-design-principles
item_id: 36687423805335
votes: 0
tags: [forum, low_sharpe]
---

# Alpha design principles

## Observations
- [summary] Alpha Design Principles

To build robust alphas:

✔ Simple &gt; Complex

The best alphas are interpretable and stable. Complexity often → overfitting.

✔ Signal-to-Noise Ratio

Financial markets are extremely noisy. A good alpha has:

small but persistent edge

stability across time regimes

monotonic relationship with returns

✔ Orthogonality

Combine alphas that are uncorrelated to enhance the portfolio Sharpe.

✔ Robustness

Do:

out-of-sample tests

cross-validation in time

rolling window analysis

stress tests on crisis periods

✔ Capacity Awareness

A great alpha that cannot scale (e.g., dependent on tiny-cap stocks) may be useless for a large fund.
- [code_template] `scale (e.g., dependent on tiny-cap stocks)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
