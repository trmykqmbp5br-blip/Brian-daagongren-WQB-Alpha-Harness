---
title: "Tips for Success in the High Capacity Alphas Competition"
type: forum_insight
permalink: memory/forum_insights/forum_29520890528151_tips-for-success-in-the-high-cap
item_id: 29520890528151
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# Tips for Success in the High Capacity Alphas Competition

## Observations
- [summary] In High Capacity Alphas Competition (HCAC), it's important to focus on submitting high-scoring Alphas. Here are some tips:

Keep Turnover Less Than 10%:

Alphas need to have a turnover of less than 10%.

For turnover < 5%, Sharpe should be >= 1.75 to get a score > 0.

For turnover between 5% and 10%, Sharpe should be >= 2.0 to get a score > 0.

Submit High-Scoring Alphas:

It's important for your total score to submit Alphas with a score > 0.

The total score formula is (sum of all Alphas' scores) / sqrt(count of Alphas), so submitting an Alpha with a score of 0 can significantly impact your overall score.

Actionable Tips to Increase Your Score:

Revise Your Simulated and Submitted Alphas:

Select those with Sharpe > 2 or > 3 in the GLB or USA region.

Implement Techniques to Lower Turnover:

Use ts_decay_linear, hump and trade_when operators.

Check new operators available for HCAC participants, regardless of their Genius Level:

ts_target_tvr_hump

ts_target_tvr_delta_limit

ts_decay_exp_window

hump_decay

Control Turnover:

Use ts_target_tvr_hump(), where the target_tvr parameter will be the turnover you want to achieve. This operator can help reduce turnover without a significant drop in Sharpe:
ts_target_tvr_hump(signal, lambda_min=0, lambda_max=1, target_tvr=0.05)

Use Risk Neutralizations:

Apply risk neutralizations in settings but manage turnover, as some neutralizations might increase the turnover of your original signal.

More concepts that you can explore:
- [code_template] `ts_target_tvr_hump(signal, lambda_min=0, lambda_max=1, target_tvr=0.05)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
