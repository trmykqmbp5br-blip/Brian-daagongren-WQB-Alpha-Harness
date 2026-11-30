---
title: "Unable to pass 'Try creating a submittable Alpha' tutorial after many attempts from 2 days"
type: forum_insight
permalink: memory/forum_insights/forum_42024487460503_unable-to-pass-try-creating-a-s
item_id: 42024487460503
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, concentrated_weight]
---

# Unable to pass "Try creating a submittable Alpha" tutorial after many attempts from 2 days

## Observations
- [summary] Hi everyone,

I've been trying to complete the "Try creating a submittable Alpha" tutorial for the last two days but haven't been able to create a submittable alpha.

Current settings:
- Region: USA
- Universe: TOP3000
- Delay: 1
- Neutralization: Subindustry
- Decay: 8
- Truncation: 0.04 (also tried 0.08)

Current alpha:

iv_difference = rank(implied_volatility_call_120 - implied_volatility_put_120);
hv_group = bucket(rank(historical_volatility_120), range="0.1,1,0.1");
group_neutralize(iv_difference, hv_group)

Current results:
- Sharpe: 1.95 (Pass)
- Turnover: 31.67% (Pass)
- Fitness: 0.97 (Fail, cutoff 1)
- Weight concentration: 15.38% (Fail)
- Sub-universe Sharpe: 0.50 (Fail)

I've also tried different IV windows, group_rank, ts_rank, scale, normalize, winsorize, and multiple decay values, but still can't make the alpha submittable.

Could someone please point me in the right direction or explain what I'm missing? I'm trying to complete the tutorial and earn the certificate.

Thank you!

If this tutorial has a reference solution or if there is a recommended type of alpha (price, volume, options, fundamentals, etc.) for passing the submission checks, I would really appreciate any guidance. I want to understand what I'm missing rather than just copy a solution.
- [code_template] `rank(implied_volatility_call_120 - implied_volatility_put_120)`
- [code_template] `bucket(rank(historical_volatility_120), range="0.1,1,0.1")`
- [code_template] `group_neutralize(iv_difference, hv_group)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
