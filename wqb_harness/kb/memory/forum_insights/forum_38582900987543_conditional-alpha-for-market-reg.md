---
title: "Conditional Alpha for Market Regimes"
type: forum_insight
permalink: memory/forum_insights/forum_38582900987543_conditional-alpha-for-market-reg
item_id: 38582900987543
votes: 0
tags: [forum, general]
---

# Conditional Alpha for Market Regimes

## Observations
- [summary] Handling regime shifts like the 2020 COVID-19 market volatility is a common challenge in alpha development. In WorldQuant Brain's Fast Expression Language, you can achieve this using the ternary operator or the if function.

You can use the following conditional syntax to toggle between two alphas:

`condition ? alpha_if_true : alpha_if_false`

The if function equivalent to the ternary operator above is as follows:

`if(cond, a, b)`

You may consider utilizing regime shift triggers in your alpha expression. These are mathematical signals that identify extreme shifts in volatility, liquidity and correlation. A few types are examined below:

1. Volatility Triggers

Provides the capability to trigger your alpha when volatility exceeds a historical percentile.

Example: Z-Score of Volatility: This triggers when the 20-day volatility is significantly higher than its average over the last year (252 days).

`trigger = ts_zscore(ts_std_dev(returns, 20), 252) > 3.0`

2. Liquidity Triggers

Liquidity gets thinned out hence bid-ask spreads widen and price impact increases.

Example: Amihud Illiquidity Proxy: This measures how much the price moves per unit of dollar volume. A high value indicates a fragile market.

`illiquidity = ts_mean(abs(returns) / (volume * close), 20); trigger = illiquidity > ts_mean(illiquidity, 252) * 2`

`3. Dispersion Triggers`

Example: Cross-Sectional Dispersion: In a crisis, stocks tend to move together (high correlation).

`dispersion = group_std_dev(returns, sector); trigger = dispersion > ts_quantile(dispersion, 500, 0.98)`
- [code_template] `ts_zscore(ts_std_dev(returns, 20), 252)`
- [code_template] `ts_mean(abs(returns) / (volume * close), 20)`
- [code_template] `ts_mean(illiquidity, 252)`
- [code_template] `group_std_dev(returns, sector)`
- [code_template] `ts_quantile(dispersion, 500, 0.98)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
