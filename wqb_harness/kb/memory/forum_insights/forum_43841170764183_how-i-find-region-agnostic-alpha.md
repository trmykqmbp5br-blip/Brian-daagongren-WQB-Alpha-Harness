---
title: "How I find Region-Agnostic alphas: a step-by-step method (and how to fix 6/8)"
type: forum_insight
permalink: memory/forum_insights/forum_43841170764183_how-i-find-region-agnostic-alpha
item_id: 43841170764183
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight]
---

# How I find Region-Agnostic alphas: a step-by-step method (and how to fix 6/8)

## Observations
- [summary] RA alphas are hard because one expression has to pass four very different regions at once. Most attempts end at 6/8: three children pass and one fails a check that more Sharpe does not fix. This is the process I use. It is slow at first, but once the pieces are in place you can build siblings much faster.

Step 1. Build a leg library before building alphas

A "leg" is one field turned into a clean cross-sectional signal. Screen each candidate field alone, in each region, with the same simple template, for example:

`group_rank(ts_backfill(FIELD, 20), country) - 0.5`

(use vec_avg(FIELD) first if the field is a VECTOR type)

Use the same settings as your RA children (delay 1, the neutralization, truncation and decay you plan to use). Record Sharpe, fitness and the check values per region. Screen with multi-simulations (10 per batch) so this is cheap.

Also try simple transforms of promising fields, because the level of a field and its change are often different signals:

`ts_zscore(FIELD, 63) ts_rank(FIELD, 252) ts_delta(FIELD, 20)`

Only use fields that exist with the SAME NAME in all four regions. Many vendors number the same concept differently per region, and a missing field silently breaks a child.

Step 2. Blend a base from legs that work in all four regions

Pick 3 to 7 legs with decent Sharpe in every region and the same sign. Blend with filter=true so a missing value does not blank the stock:

`a = group_rank(LEG_A, country);
b = group_rank(LEG_B, country);
c = group_rank(LEG_C, country);
add(add(multiply(a-0.5, 0.4), multiply(b-0.5, 0.3), filter=true),
multiply(c-0.5, 0.3), filter=true)`

Centre every rank (x - 0.5) before weighting, so a missing leg counts as neutral, not as the lowest score.

Fast legs (high turnover) hurt fitness. Smooth them with ts_decay_linear or ts_decay_exp_wi
- [code_template] `group_rank(ts_backfill(FIELD, 20), country)`
- [code_template] `vec_avg(FIELD) first if the field is a VECTOR type)`
- [code_template] `ts_zscore(FIELD, 63) ts_rank(FIELD, 252) ts_delta(FIELD, 20)`
- [code_template] `group_rank(LEG_A, country)`
- [code_template] `group_rank(LEG_B, country)`
- [code_template] `group_rank(LEG_C, country)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
