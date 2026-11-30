---
title: "5 COMMON MISTAKESS THAT KILL ALPHA PERFORMANCE"
type: forum_insight
permalink: memory/forum_insights/forum_40541291401751_5-common-mistakess-that-kill-alp
item_id: 40541291401751
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# 5 COMMON MISTAKESS THAT KILL ALPHA PERFORMANCE

## Observations
- [summary] After building and testing hundreds of alphas, I noticed a few recurring issues that quietly destroy performance:

Overusing raw momentum signals
Simple price momentum often looks good in IS but decays quickly during the OS period.

Ignoring neutralization effects
Sector / industry biases can create fake predictive power.

High turnover disguised as strong Sharpe
A good alpha isn't just predictive — it must survive transaction costs.

Too much operator complexity
More layers ≠ more edge. Sometimes
`rank(ts_rank(x,20))`
beats a 15-operator monster.

Not stress-testing decay windows
Robust signals should survive parameter variation.

Curious: what’s the most underrated Brain operator in your workflow?
- [code_template] `rank(ts_rank(x,20))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
