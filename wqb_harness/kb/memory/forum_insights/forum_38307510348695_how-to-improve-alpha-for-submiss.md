---
title: "HOW TO IMPROVE ALPHA FOR SUBMISSION"
type: forum_insight
permalink: memory/forum_insights/forum_38307510348695_how-to-improve-alpha-for-submiss
item_id: 38307510348695
votes: 0
tags: [forum, low_sharpe]
---

# HOW TO IMPROVE ALPHA FOR SUBMISSION

## Observations
- [summary] 1. Focus on signal uniqueness
- Goal: Ensure the alpha captures a unique aspect of market behavior not already covered by common factors.
- Example: Instead of a simple momentum alpha (ts_rank(close, 20)), combine momentum with a surprise factor like earnings revisions:
alpha = ts_rank(close * earnings_revision_score, 20);

- Why unique: Earnings revisions add a fundamental surprise element missing in plain momentum.

2. Add robustness checks
- Goal: Show the alpha works across time periods, sectors, or market conditions.
- Example: Test the alpha on:
- Different time periods (e.g., 2010–2015 vs. 2016–2020).
- Sectors (tech vs. utilities).
- Market regimes (bull vs. bear).
- How to include: “Tested on USA/D1/TOP3000 with IS/OOS split → stable performance.”

3. Highlight economic intuition
- Goal: Explain the economic rationale behind the alpha.
- Example: “Captures post-earnings drift by ranking stocks with high earnings surprises * recent volume.”
- Why it works: Volume confirms institutional buying after earnings surprises.

4. Optimize parameters systematically
- Goal: Show improved performance via parameter optimization.
- Example: Grid search for ts_rank(close, N) with N = 10, 20, 30 → pick N=20 for best Sharpe.
alpha = ts_rank(close, 20); // optimized over 10–50 days

5. Compare to benchmarks
- Goal: Show how the alpha outperforms simple benchmarks.
- Example: “Sharpe = 1.8 vs. market index Sharpe = 0.5 in TOP3000.”
- Why it helps: Demonstrates alpha adds value beyond simple strategies.
- [code_template] `ts_rank(close, 20))`
- [code_template] `ts_rank(close * earnings_revision_score, 20)`
- [code_template] `ts_rank(close, N)`
- [code_template] `ts_rank(close, 20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
