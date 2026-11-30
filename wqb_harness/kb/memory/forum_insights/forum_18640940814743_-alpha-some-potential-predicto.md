---
title: "【Alpha灵感】Some potential predictors in Alpha Research"
type: forum_insight
permalink: memory/forum_insights/forum_18640940814743_-alpha-some-potential-predicto
item_id: 18640940814743
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】Some potential predictors in Alpha Research

## Observations
- [summary] Time-Series and Cross-Sectional Stock Return Forecasting: New Machine Learning Methods

Author: David Rapach, Guofu Zhou

Inspiration：This paper extends the machine learning methods developed in Han et al. (2019) for forecasting cross-sectional stock returns to a time-series context. The methods use the
elastic net
to refine the simple combination return forecast from Rapach et al. (2010). In a time-series application focused on forecasting the US market excess return using a large number of
potential predictors,
we find that the elastic net refinement substantively improves the simple combination forecast, thereby providing one of the best market excess return forecasts to date. We also discuss the cross-sectional return forecasts developed in Han et al. (2019), highlighting how machine learning methods can be used to improve combination forecasts in both the
time-series and cross-sectional dimensions

U
seful datafields on BRAIN:

Term  Datafield  Dataset

forecast  anl34_Stockdivforecasts_expectedamount  Analyst34

earning per share  anl4_epsa_flag  Analyst4

dividend per share  anl4_af_div_flag  Analyst4

Expression:

log(ts_sum(anl4_epsa_flag,240))-log(sp500) -> EP

log(ts_decay_linear(anl4_epsa_flag,240))+log(sp500) -> EP

-log(ts_decay_linear(act_12m_dps_value,60))+log(sp500) -> DP

log(ts_decay_linear(anl4_epsa_flag,240))-log(sp500) -> EP
- [code_template] `ts_sum(anl4_epsa_flag,240))-log(sp500)`
- [code_template] `ts_decay_linear(anl4_epsa_flag,240))+log(sp500)`
- [code_template] `ts_decay_linear(act_12m_dps_value,60))+log(sp500)`
- [code_template] `ts_decay_linear(anl4_epsa_flag,240))-log(sp500)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
