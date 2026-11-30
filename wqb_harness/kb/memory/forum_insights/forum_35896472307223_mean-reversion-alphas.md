---
title: "Mean Reversion Alphas"
type: forum_insight
permalink: memory/forum_insights/forum_35896472307223_mean-reversion-alphas
item_id: 35896472307223
votes: 0
tags: [forum, concentrated_weight]
---

# Mean Reversion Alphas

## Observations
- [summary] In WorldQuant Brain, a mean reversion alpha predicts that: Stocks that recently outperformed will underperform soon, and vice versa.It typically uses time-series operators like:

ts_delta()

ts_rank()

ts_zscore()

ts_mean()

rank() and sometimes adds group normalization (e.g., group_neutralize()) or decay.

Simple Mean Reversion Alpha Examples

1️⃣ Basic Price Reversal

alpha = -1 * ts_delta(rank(close), 5)

Idea: Stocks that rose the most in the last 5 days are likely to fall back, and vice versa.
Rationale: Prices revert to mean after short-term overreaction.
Type: Short-term mean reversion.

2️⃣ Z-Score of Price Deviation

alpha = -1 * ts_zscore(close, 20)

Idea: Stocks trading far above their 20-day mean are likely to fall; those below it likely to rise.
Rationale: Z-score captures how extreme the price is relative to its mean.
Type: Medium-term mean reversion.

---

3️⃣ Volume-Adjusted Mean Reversion

alpha = -1 * rank(ts_delta(close, 5) / ts_mean(volume, 20))

Idea: Large price moves not supported by strong volume are likely to reverse.
Rationale: Price surges without volume support are often temporary.
Type: Short-term, volume-based mean reversion.

4️⃣ Residual Mean Reversion

res = close / ts_mean(close, 20)
alpha = -1 * rank(res)

Idea: Stocks priced high relative to their recent mean tend to drop.
Rationale: Overextended deviations revert to equilibrium.
Type: Ratio-based mean reversion.

5️⃣ Industry-Neutral Mean Reversion

a = -1 * ts_delta(rank(close), 5)
alpha = group_neutralize(a, industry)

Idea: Same as (1), but neutralized across industries to avoid sector bias.
Rationale: Isolates idiosyncratic reversals rather than sector trends.

6️⃣ Decay-Weighted Mean Reversion

alpha = -1 * ts_decay_linear(ts_rank(close, 10), 5)

Idea: Puts more weight on rece
- [code_template] `rank() and sometimes adds group normalization (e.g., group_neutralize())`
- [code_template] `ts_delta(rank(close), 5)`
- [code_template] `ts_zscore(close, 20)`
- [code_template] `rank(ts_delta(close, 5) / ts_mean(volume, 20))`
- [code_template] `ts_mean(close, 20)`
- [code_template] `rank(res)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
