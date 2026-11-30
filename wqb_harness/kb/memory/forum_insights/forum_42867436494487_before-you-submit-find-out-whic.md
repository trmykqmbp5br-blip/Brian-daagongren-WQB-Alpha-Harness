---
title: "Before You Submit: Find Out Which Year Is Carrying Your Alpha"
type: forum_insight
permalink: memory/forum_insights/forum_42867436494487_before-you-submit-find-out-whic
item_id: 42867436494487
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, concentrated_weight, low_margin]
---

# Before You Submit: Find Out Which Year Is Carrying Your Alpha

## Observations
- [summary] A strong Summary number can hide a one-year hero. Before changing the expression, open the IS year grid and read yearly_stats row by row.

Start with yearly Sharpe, Fitness, returns, turnover, drawdown, and margin. Mark every weak or negative year instead of averaging the problem away. The question is not only “what is the aggregate Sharpe?” but “which years are carrying it, and does the economic sign still make sense in the weaker years?”

Worked example

Test the same core under one controlled settings family:

group_neutralize(rank(-ts_mean(returns, 60)), industry)

Here, strong recent returns are shorted and weak recent returns are bought. That is a simple mean-reversion sign, so I check that the sign remains sensible across the yearly rows rather than flipping because of one unusually profitable period.

Use Delay 1 with P2Y, Pasteurization ON, Unit Handling VERIFY, truncation 0.05 or 0.08, and compare decay 8, 12, and 16. Keep the rest of the settings fixed. This makes the test useful: you are checking whether smoothing improves the whole path, not mixing several changes and guessing what helped.

If only one year improves when decay rises, the smoother position path is hiding an unstable core. It may reduce turnover while leaving the underlying signal dependent on one regime. If most years improve while turnover falls, retain the better setting and inspect the sub-universe ladder and investability checks next.

The Delay-1 submission floor is |Sharpe| >= 1.58, |Fitness| >= 1.0, turnover <= 70%, and prod/self correlation < 0.70. Those are entry gates, not a stopping point. For a stronger consultant book, keep climbing toward |IS Sharpe| > 4, |Fitness| > 4, turnover < 15% and preferably 8-12%, and prod correlation < 0.40.

OS must remain useful and should normally be weaker than the cleaner IS print. A dead OS result is not rescued by one spectacular IS year. I keep the alpha only
- [code_template] `group_neutralize(rank(-ts_mean(returns, 60)), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
