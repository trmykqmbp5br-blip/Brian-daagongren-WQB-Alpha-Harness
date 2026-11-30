---
title: "Why the Same Alpha Flips Sign Across Regions: A Delay-1 Transfer Test"
type: forum_insight
permalink: memory/forum_insights/forum_43280593467671_why-the-same-alpha-flips-sign-ac
item_id: 43280593467671
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, low_margin]
---

# Why the Same Alpha Flips Sign Across Regions: A Delay-1 Transfer Test

## Observations
- [summary] A signal that works in one region can keep its shape but lose its economic sign somewhere else. Don’t assume that a positive Sharpe in ASI means the same expression should be used in USA, GLB, or IND.

Start with the hypothesis

For a five-day reversal idea, the thesis is: recent winners are temporarily expensive and should be short, while recent losers should be long. The intended FastExpr is:

group_neutralize(-rank(ts_mean(returns,5)), industry)

The minus sign is part of the economics, not a cosmetic setting. Removing it changes the thesis from reversal to momentum.

Run the sign audit

1. Simulate the expression and its exact negative under identical settings:

group_neutralize(-rank(ts_mean(returns,5)), industry)
-group_neutralize(-rank(ts_mean(returns,5)), industry)

Keep region, universe, Delay 1, neutralization, truncation, pasteurization, and decay unchanged. Record signed Sharpe, signed Fitness, margin, turnover, and the long-versus-short behavior. Absolute Sharpe alone hides the answer: an alpha with Sharpe -2.0 is not equivalent to one with Sharpe +2.0 when the economic direction matters.

2. Check what the positions are actually doing. In the reversal version, stocks with high recent returns should receive the short side and stocks with low recent returns should receive the long side. If the opposite is happening, first inspect the sign and field definition before changing lookbacks or adding operators.

3. Repeat the same two-expression test in every intended target scope. A USA result is not a GLB result, and an ASI result is not an IND result. For USA, an INDUSTRY-neutralized version is a reasonable starting point. For GLB, test the applicable COUNTRY or double-group risk treatment rather than copying USA settings blindly.

The Asia mirror warning

In Asia, (-1) × alpha is not a perfect portfolio mirror. Coverage, listings, country composition, liquidity, group membership,
- [code_template] `group_neutralize(-rank(ts_mean(returns,5)), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
