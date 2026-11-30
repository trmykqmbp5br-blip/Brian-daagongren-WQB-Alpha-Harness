---
title: "Fixing Weight Concentration and Sub-Universe Failures"
type: forum_insight
permalink: memory/forum_insights/forum_44202036093079_fixing-weight-concentration-and
item_id: 44202036093079
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe, concentrated_weight]
---

# Fixing Weight Concentration and Sub-Universe Failures

## Observations
- [summary] Your alpha has a great Sharpe, then the submission check fails on sub-universe or weight. Frustrating, right?

This is one of the most fixable problems on the platform.

Here is the usual path out.

Step 1: Always set neutralization.

Industry or subindustry neutralization removes broad group bets and stabilizes your PnL.

Use

group_neutralize

when you need finer control.

Step 2: Winsorize outliers.

Extreme values drive weight concentration, and the single-stock weight limit is

below 10%
Try:

`winsorize(signal, std=3)`

Step 3: Set truncation to 0.05–0.10.

This caps single-stock weight directly.

Winsorize plus truncation 0.05 fixes most concentration failures.

Step 4: Avoid size multipliers.

Terms like

`rank(-assets)`

or

`1-rank(cap)`

skew the weight distribution toward large or small names and often fail the sub-universe test.

Step 5: Check your universe.

Options and news data usually behave better in

TOP1000

than TOP3000, because liquid stocks carry cleaner signals.

Step 6: Know the sub-universe rule.

The sub-universe Sharpe must be at least

0.75 × √(sub_size/alpha_size) × alpha_sharpe
If it fails, your signal is probably living in illiquid names, so give liquid stocks more weight.

Cap the outliers, neutralize, and keep the signal from leaning on illiquid stocks.

Let us try this Quants.</
- [code_template] `winsorize(signal, std=3)`
- [code_template] `rank(-assets)`
- [code_template] `rank(cap)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
