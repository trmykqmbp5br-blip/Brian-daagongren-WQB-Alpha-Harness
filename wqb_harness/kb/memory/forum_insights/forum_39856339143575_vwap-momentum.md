---
title: "VWAP Momentum"
type: forum_insight
permalink: memory/forum_insights/forum_39856339143575_vwap-momentum
item_id: 39856339143575
votes: 0
tags: [forum, concentrated_weight]
---

# VWAP Momentum

## Observations
- [summary] REGIME-BASED MOMENTUM SIGNALS

One alpha I developed is a cross-sectional momentum-based signal that conditions trades on a short-term price regime. The signal is expressed as:

trade_when((vwap) >= ts_mean(vwap, 20), ts_rank(cusip, 252), -1)

This alpha activates only when the current VWAP is above its 20-day moving average, indicating a positive short-term price regime. Within this regime, it ranks securities cross-sectionally using a long-horizon ranking proxy and takes positions accordingly.

CORE IDEA

The core idea is to combine regime filtering with cross-sectional ranking.

First, the VWAP condition acts as a trend filter. When VWAP is above its 20-day average, it suggests short-term strength or accumulation, so the model only engages in trading during these favorable conditions.

Second, the cross-sectional ranking introduces dispersion across instruments. By ranking securities over a long horizon, the strategy differentiates relative positioning across the universe, allowing it to allocate capital toward instruments with stronger structural characteristics.

Overall, the alpha attempts to exploit momentum persistence while avoiding unfavorable regimes, improving both signal quality and stability.

The alpha uses the following data fields and operators:

Data fields:

vwap: Volume-weighted average price, used as a proxy for fair value and short-term trend.

cusip: A unique identifier used here as a cross-sectional ranking input.

Operators:

ts_mean(vwap, 20): Computes the 20-day moving average of VWAP to define the trading regime.

ts_rank(cusip, 252): Applies a long-horizon time-series ranking to generate cross-sectional differentiation.

trade_when(condition, signal, -1): Executes trades only when the VWAP condition is satisfied, otherwise stays inactive.
- [code_template] `trade_when((vwap) >= ts_mean(vwap, 20), ts_rank(cusip, 252), -1)`
- [code_template] `ts_mean(vwap, 20)`
- [code_template] `ts_rank(cusip, 252)`
- [code_template] `trade_when(condition, signal, -1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
