---
title: "Long vs. Short Count Balance — The Hidden Driver of SuperAlpha Performance"
type: forum_insight
permalink: memory/forum_insights/forum_31282387981591_long-vs-short-count-balance-t
item_id: 31282387981591
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# Long vs. Short Count Balance — The Hidden Driver of SuperAlpha Performance

## Observations
- [summary] We often focus on IR, Sharpe, and turnover — but one metric quietly influencing your SuperAlpha’s OS performance is the
balance between long and short counts

A lopsided signal — one that’s always long or always short — may look strong in-sample, but often struggles in OS due to
overexposure
,
lack of diversification
, or
market regime shifts

My Recent Test — With a Twist

In a recent SuperAlpha, I tracked
long/short skew
on purpose — not to eliminate it, but to understand its
impact when paired with consistent return strength

`own*(turnover < 0.3 && operator_count < 15)

stats = generate_stats(alpha);

skew = abs(stats.long_count - stats.short_count);
intensity = ts_mean(stats.returns, 20);
score = intensity * skew;

ts_rank(score, 10)`

This combo rewards signals with
strong directional conviction
, but only when paired with stable return behavior.

The Result? Outperformance:

As the chart shows, this SuperAlpha
outperformed the Equal Weight version
significantly over time. Even though the logic embraces imbalance, it
does so selectively
— ensuring that when the long/short skew appears, it’s supported by meaningful return dynamics.

Key Insight:

Long/short balance matters
— especially for stability and OS robustness.
But when skew is
driven by strong signal quality
, it can be an edge — not a flaw.

If you're seeing unstable OS behavior, check your
long/short counts
. But don’t be afraid to let your alpha lean —
if it knows where it's going.
- [code_template] `ts_mean(stats.returns, 20)`
- [code_template] `ts_rank(score, 10)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
