---
title: "Hyperparameter Fragility in Alphas — When a Small Parameter Change Wrecks Your Sharpe"
type: forum_insight
permalink: memory/forum_insights/forum_34067754174871_hyperparameter-fragility-in-alph
item_id: 34067754174871
votes: 0
tags: [forum, low_sharpe, concentrated_weight]
---

# Hyperparameter Fragility in Alphas — When a Small Parameter Change Wrecks Your Sharpe

## Observations
- [summary] Hyperparameter Fragility in Alphas — When a Small Parameter Change Wrecks Your Sharpe

If you have an Alpha with 5 operators (repeats count) and 2 data fields, and changing just one parameter — e.g.,
`ts_mean(x, 3)`
→
`ts_mean(x, 4)`
— causes Sharpe to drop by 20–30%, how likely is it that the Alpha is overfit?

I think sharp sensitivity to minor parameter shifts is often a warning sign, though not conclusive on its own. Some short-horizon signals genuinely operate in narrow bands where performance changes quickly with the window, while others are simply tuned too tightly to in-sample noise. The distinction usually shows up when you test the idea across regimes, instruments, and nearby parameter “families” rather than in isolation.

It’s also worth remembering that different smoothing operators have different natural tolerances.
`ts_mean`
(equal-weight) tends to be a bit more forgiving to small horizon changes;
`ts_decay_linear`
and
`ts_decay_exp_window`
(weighted decay) are inherently smoother, so comparable fragility in those can be an even stronger sign that something is unstable. Conversely, if a decay-based smoother shows stability, that stability often extends further in the parameter space.

At the
Super Alpha level
, the picture is different. Because these are usually composites of many Regular Alphas (usually dozens of signals), idiosyncratic fragility in any single component
- [code_template] `ts_mean(x, 3)`
- [code_template] `ts_mean(x, 4)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
