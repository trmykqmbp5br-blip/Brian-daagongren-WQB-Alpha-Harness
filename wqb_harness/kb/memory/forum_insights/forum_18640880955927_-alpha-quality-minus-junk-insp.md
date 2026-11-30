---
title: "【Alpha灵感】Quality Minus Junk-inspiration"
type: forum_insight
permalink: memory/forum_insights/forum_18640880955927_-alpha-quality-minus-junk-insp
item_id: 18640880955927
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】Quality Minus Junk-inspiration

## Observations
- [summary] 1. 文章标题及作者：Quality Minus Junk

Asness, C. S., Frazzini, A., & Pedersen, L. H. (2019).

Review of Accounting Studies, 24(1),

DOI：10.1007/s11142-018-9470-2

2. 投资者倾向于为“质量”更高的股票支付更高的购买价，该文章从quality角度出发，用profitability, growth, safety三方面来描述股票的质量

3. 相关数据集：mdf_gpr,assets, mdf_rec, mdf_rac, mdf_coa, mdf_grm, systematic_risk_last_30_days, star_sr_leverage, mdf_roe, oth434_model_ohlson_oscore

4.策略PnL

5. 改进思路：对quality指标使用不同的数据集进行描述，在不同的国家与不同的中性化条件下也许能取得更好的表现

6. alpha表达式：

pfb=zscore(zscore(mdf_gpr/assets)+zscore(mdf_rec)+zscore(mdf_rac)+zscore(mdf_coa/assets)+zscore(mdf_grm));

t=20;

grow=zscore(zscore(ts_delta(mdf_gpr/assets,t)/ts_delay(mdf_gpr/assets,t))+zscore(ts_delta(mdf_rec,t)/ts_delay(mdf_rec,t))+zscore(ts_delta(mdf_coa/assets,t)/ts_delay(mdf_coa/assets,t))+zscore(ts_delta(mdf_grm,t)/ts_delay(mdf_grm/assets,t)));

safe=zscore(zscore(systematic_risk_last_30_days)+zscore(star_sr_leverage)+zscore(oth434_model_ohlson_oscore)+zscore(ts_std_dev(mdf_roe, t)));

a=zscore(pfb+grow+safe);

a
- [code_template] `zscore(zscore(mdf_gpr/assets)+zscore(mdf_rec)+zscore(mdf_rac)+zscore(mdf_coa/assets)+zscore(mdf_grm))`
- [code_template] `zscore(zscore(ts_delta(mdf_gpr/assets,t)/ts_delay(mdf_gpr/assets,t))+zscore(ts_delta(mdf_rec,t)/ts_delay(mdf_rec,t))`
- [code_template] `zscore(ts_delta(mdf_coa/assets,t)/ts_delay(mdf_coa/assets,t))+zscore(ts_delta(mdf_grm,t)/ts_delay(mdf_grm/assets,t)))`
- [code_template] `zscore(zscore(systematic_risk_last_30_days)+zscore(star_sr_leverage)+zscore(oth434_model_ohlson_oscore)+zscore(ts_std_dev(mdf_roe, t)))`
- [code_template] `zscore(pfb+grow+safe)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
