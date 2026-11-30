---
title: "Using the `hump` operator to solve the Sub-universe Sharpe issue."
type: forum_insight
permalink: memory/forum_insights/forum_34200327768471_using-the-hump-operator-to-sol
item_id: 34200327768471
votes: 0
tags: [forum, high_turnover, low_sharpe, low_sub_universe_sharpe]
---

# Using the `hump` operator to solve the Sub-universe Sharpe issue.

## Observations
- [summary] This article analyzes the common "Sub-universe Sharpe is below cutoff" error when submitting an Alpha and suggests using the
hump(x, hump=)
operator as an effective solution, particularly for controlling volatility and reducing turnover rate, compared to other popular operators like
ts_mean
and
ts_decay_linear

1. Root of the Problem

When encountering the "Sub-universe Sharpe is below cutoff" error, the cause can stem from one of the following issues:

Ineffective Signal:
The Alpha generates all-zero, NaN, or completely random values in a specific sub-universe (e.g., USA TOP1000), failing to produce meaningful returns.

Extreme Values:
A few stocks have abnormally high Alpha values, leading to undesirable amplification during the neutralization process.

Liquidity Mismatch:
The Alpha works well on illiquid stocks (like the tail end of the TOP3000) but becomes useless when applied to a more liquid sub-universe like the TOP1000.

2. Analysis of the hump Operator's Principle

The main objective of
hump(x, hump=0.01)
is to limit the daily change in Alpha values, thereby smoothing the output signal, reducing the portfolio turnover rate, and mitigating sub-universe risk.

Mechanism:

`limit = hump * group_sum(abs(alpha_values), market)`

alpha_values:
The original Alpha values you generate for each stock.

hump:
A proportional parameter that sets a limit on the maximum daily change.

group_sum(abs(alpha_values), market):
Calculates the total intensity (sum of absolute values) of the Alpha signal in the current market.

Economic Meaning:
- [code_template] `hump(x, hump=)`
- [code_template] `hump(x, hump=0.01)`
- [code_template] `group_sum(abs(alpha_values), market)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
