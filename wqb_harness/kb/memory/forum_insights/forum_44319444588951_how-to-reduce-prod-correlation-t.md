---
title: "How to reduce prod correlation to 0.6"
type: forum_insight
permalink: memory/forum_insights/forum_44319444588951_how-to-reduce-prod-correlation-t
item_id: 44319444588951
votes: 0
tags: [forum, low_fitness, low_sharpe, concentrated_weight, self_correlation]
---

# How to reduce prod correlation to 0.6

## Observations
- [summary] Change the core data family / economic logic (highest impact)
Switch from pure price-volume to fundamentals, analyst estimates, options flow, news sentiment, or another less-overlapped category. Alphas that share the same underlying driver stay highly correlated no matter how you transform them.​
GitHub
Change neutralization
Try SUBINDUSTRY, INDUSTRY, SECTOR, MARKET, or factor neutralization. Different residual exposures reduce overlap with the production book.
Change the time horizon
Longer/shorter lookbacks (ts_mean, ts_rank, ts_delta, ts_corr, etc.).
Higher or lower decay (especially useful for technical signals).
Different horizons capture different information and trade at different frequencies.
Signal transformations
Operator family: rank ↔️ zscore / scale / ts_rank.
Power / signed_power (e.g., exponent 2 → 0.5).
Log or other non-linear transforms on volume or size.
Conditional logic / trade_when so the alpha only acts under specific regimes (high volume, low volatility, etc.).
Orthogonalize against the correlated component
If you can identify the production alphas it correlates with, residualize your signal against them (or against common factors) using operators such as regression_neut or by constructing an explicit residual. This is one of the more direct ways to push correlation down.
Mix orthogonal signals
Combine your idea 50/50 (or other weights) with a genuinely different, low-correlation alpha. The resulting PnL series usually has lower max correlation to the production set.
Practical Workflow
Simulate → check the PROD_CORRELATION metric (API endpoint /alphas/{id}/correlations/prod).
If max correlation > 0.6–0.7, apply one of the changes above and re-simulate.
Prefer changes that also keep Sharpe / Fitness acceptable; pure noise injection destroys performance.
Measure correlation on daily returns / PnL differences, not cumulative PnL (cumulative series are almost always highly cor
- [code_template] `signed_power (e.g., exponent 2 → 0.5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
