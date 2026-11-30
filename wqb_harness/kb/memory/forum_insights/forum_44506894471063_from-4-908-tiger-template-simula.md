---
title: "From 4,908 Tiger-Template Simulations to 2 Submittable Alphas: What Self-Correlation Taught Me"
type: forum_insight
permalink: memory/forum_insights/forum_44506894471063_from-4-908-tiger-template-simula
item_id: 44506894471063
votes: 0
tags: [forum, low_fitness, low_sharpe, self_correlation]
---

# From 4,908 Tiger-Template Simulations to 2 Submittable Alphas: What Self-Correlation Taught Me

## Observations
- [summary] The Tiger template is a family of two-field regression expressions. Its common form is:

ts_regression(ts_zscore(A, 500), ts_zscore(B, 500), 500)

I ran a controlled batch study to understand which variants survive not only the performance thresholds, but also the correlation checks required before submission.

EXPERIMENT SETUP

- Region: USA

- Universe: TOP3000

- Delay: 1

- Total simulations: 4,908

- Datasets: Analyst, Fundamental, Model, and Price Volume

- Dataset IDs: analyst4, fundamental2, fundamental6, model16, model51, pv1, pv13

- Main neutralizations: Industry and Subindustry

- Main variants: cross-sectional residual, time-series residual, inverse residual volatility, standardized residual, R-squared, lagged beta, and time-trend residual

One implementation detail is important: rettype=6 is R-squared, not residual standard deviation. Misunderstanding the return type can lead to an incorrect economic interpretation of the signal.

RESULTS

- 4,023 COMPLETE simulations

- 840 simulation errors

- 45 POST failures

- 24 candidates with Sharpe >= 1.25 and Fitness >= 1.0

- 2 candidates that also passed the final self-correlation screen and were submitted successfully

Only about 0.05% of completed simulations became submittable alphas. The largest bottleneck was not Sharpe or Fitness. It was self-correlation.

Several R-squared variants, especially on Price Volume data, showed good in-sample metrics but self-correlation around 0.84 to 1.00. They were statistically attractive but not sufficiently distinct from existing alphas.

WHAT WORKED BETTER

1. Change information, not only parameters

Changing decay, neutralization, or a nearby lookback often leaves the c
- [code_template] `ts_regression(ts_zscore(A, 500), ts_zscore(B, 500), 500)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
