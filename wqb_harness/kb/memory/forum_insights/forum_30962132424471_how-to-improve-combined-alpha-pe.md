---
title: "How to improve Combined Alpha Performance and Combined Selected Alpha Performance"
type: forum_insight
permalink: memory/forum_insights/forum_30962132424471_how-to-improve-combined-alpha-pe
item_id: 30962132424471
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, self_correlation]
---

# How to improve Combined Alpha Performance and Combined Selected Alpha Performance

## Observations
- [summary] 1. Diversify the Alpha Pool

- Reduce Inter-Alpha Correlation: Prioritize alphas with pairwise correlations below 0.3–0.4 to minimize redundancy. Avoid "cloned alphas" with overlapping logic.

- Implementation: Use correlation matrices and PCA to identify redundant signals.

- Added Insight: Low-correlation alphas improve robustness during market regime shifts.

2. Optimize Turnover and Coverage

- Minimize Turnover: Use operators like trade_when, ts_delta_limit, or hump to restrict unnecessary trades. Example: trade_when(condition, alpha, 0).

- Cost Impact: High turnover erodes returns via transaction costs and slippage.

- Maximize Coverage: Increase long_count and short_count for broader exposure while respecting liquidity constraints.

- Rationale: Reduces idiosyncratic risk and captures cross-sector opportunities.

3. Strengthen Out-of-Sample (OS) Validity

- Avoid Overfitting: Test alphas across regions (US, HK, JP), sub-universes (sector-neutral), and time periods (bull/bear markets).

- Use walk-forward analysis for stability validation.

- OS Priority: Discard alphas with strong In-Sample (IS) but weak OS performance.

4. SuperAlpha Selection Criteria

- Key Metrics: Prioritize alphas with:

- OS Sharpe Ratio >1.2

- Low prod_correlation (cross-alpha dependency)

- Stable fitness (consistent IC/IR over time)

- Coverage >70% of the universe

- Portfolio Size: Target 10–15 high-quality alphas to avoid dilution.

5. Fix Sub-Universe Sharpe Errors

- Liquidity Filtering: Exclude low-liquidity stocks with rules like: if_else(rank(volume) > 0.5, alpha, 0)
- Neutralization: Apply sector/market-cap neutralization to reduce concentration risk.

- Added Insight: Low-liquidity stocks amplify turnover and execution risk.
- [code_template] `trade_when(condition, alpha, 0)`
- [code_template] `if_else(rank(volume) > 0.5, alpha, 0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
