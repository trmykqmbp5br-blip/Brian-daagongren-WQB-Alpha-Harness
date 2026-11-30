---
title: "Learned the Expensive Way #1: we graded 68 alpha repairs — most of our fixes did nothing"
type: forum_insight
permalink: memory/forum_insights/forum_42220796419863_learned-the-expensive-way-1-we
item_id: 42220796419863
votes: 0
tags: [forum, low_fitness, low_sharpe, low_sub_universe_sharpe, concentrated_weight]
---

# Learned the Expensive Way #1: we graded 68 alpha repairs — most of our fixes did nothing

## Observations
- [summary] WHAT WE BELIEVED

That there is a standard list of fixes for a failing alpha — tighten truncation, winsorize the tail, wrap it in a rank — and you work down the list until something clears. We had that list. We ran it automatically on every failing alpha for weeks.

WHAT WE MEASURED

We graded 68 repair attempts by whether they actually cleared the check they were aimed at. Against ROBUSTNESS failures:

group_rank(expr, industry) wrap - 6 of 20 cleared (30%)

ts_decay_linear over a rank - 1 of 8 (13%)

truncation tightening only - 0 of 15 (0%)

winsorize(expr, std=2.0) only - 0 of 25 (0%)

Truncation and winsorize, the two we reached for first and the two most commonly suggested, cleared zero out of forty attempts between them.

Then we asked the same question about CONCENTRATED_WEIGHT specifically, over 72 hours of USA simulations, and got the opposite answer:

truncation 0.01 - 12% still failed

truncation 0.02 - 10% still failed

truncation 0.03 - 0% still failed (0 fails / 100 passes)

Across all fitness levels that is 570 failures at truncation 0.02 against 3 at 0.03.

THE ACTUAL LESSON

Truncation is not a weak fix. It is a precise one. It is the mechanism for CONCENTRATED_WEIGHT, because that check is about how much weight sits in one name, and capping the weight is what addresses it. Pointed at a robustness failure instead — a thin sub-universe Sharpe, a bad ladder — it goes 0 for 15, because it was never touching the cause.

We were not using a weak repair. We were using the right repair on the wrong failure, and then reading the result as "repairs mostly do not work."

What we changed: read the failing check name first, then pick the repair that addresses that specific mechanism. Same recipes, reordered by which check actually failed. The yield per simulation changed completely.

WHAT IT COST US: weeks of repair simulations spent on recipes with 0
- [code_template] `group_rank(expr, industry) wrap - 6 of 20 cleared (30%)`
- [code_template] `winsorize(expr, std=2.0) only - 0 of 25 (0%)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
