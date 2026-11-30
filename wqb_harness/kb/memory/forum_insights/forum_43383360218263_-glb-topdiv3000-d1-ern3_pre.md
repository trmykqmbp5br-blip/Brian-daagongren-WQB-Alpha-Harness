---
title: "【经验记录】GLB/TOPDIV3000/D1：ern3_pre_interval 外层算子扫描（2026-09-10 实测）"
type: forum_insight
permalink: memory/forum_insights/forum_43383360218263_-glb-topdiv3000-d1-ern3_pre
item_id: 43383360218263
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# 【经验记录】GLB/TOPDIV3000/D1：ern3_pre_interval 外层算子扫描（2026-09-10 实测）

## Observations
- [summary] 【经验记录】GLB/TOPDIV3000/D1：ern3_pre_interval 外层算子扫描（2026-09-10 实测）

记录今天在我自己账号上做的一组 IS 回测，设置固定为 GLB / TOPDIV3000 / Delay 1，字段以
`ts_backfill(ern3_pre_interval, 126)`
为主信号。

中间层（两种）

`ts_corr(ts_backfill(ern3_pre_interval, 126), cap, 3)`

`ts_co_kurtosis(ts_backfill(ern3_pre_interval, 126), vwap, 5)`

外层算子实测（IS）

alpha_id

表达式

Sharpe

Fitness

Turnover

xAY3JRdm

`ts_min_max_diff(ts_corr(ts_backfill(ern3_pre_interval, 126), cap, 3), 126)`

1.63

0.55

0.366

npKdL32E

`ts_min_max_diff(ts_co_kurtosis(ts_backfill(ern3_pre_interval, 126), vwap, 5), 5)`

0.55

0.09

0.513

P0Z2k6vL

`ts_max_diff(ts_co_kurtosis(ts_backfill(ern3_pre_interval, 126), vwap, 5), 126)`

0.53

0.14

0.237

6Xrj51RL

`ts_entropy(ts_corr(ts_backfill(ern3_pre_interval, 126), cap, 3), 126)`

0.36

0.13

0.155

A10Nobnw

`ts_max_diff(ts_co_kurtosis(ts_backfill(ern3_pre_interval, 126), vwap, 5), 252)`

0.33

0.08

0.208

rK5OZA29

`ts_moment(ts_corr(ts_backfill(ern3_pre_interval, 126), cap, 3), 66, k=3)`

0.28

0.06

0.095

3q9X8xae

`ts_av_diff(ts_co_kurtosis(ts_backfill(ern3_pre_interval, 126), vwap, 5), 5)`

0.18

0.02

0.534

78ZNeJzx

`ts_ir(ts_corr(ts_backfill(ern3_pre_interval, 126), cap, 3), 5)`

0.03

0.00

0.323

qMWxQdgP

`ts_kurtosis(ts_co_kurtosis(ts_backfill(ern3_pre_interval, 1`
- [code_template] `ts_backfill(ern3_pre_interval, 126)`
- [code_template] `ts_corr(ts_backfill(ern3_pre_interval, 126), cap, 3)`
- [code_template] `ts_co_kurtosis(ts_backfill(ern3_pre_interval, 126), vwap, 5)`
- [code_template] `ts_min_max_diff(ts_corr(ts_backfill(ern3_pre_interval, 126), cap, 3), 126)`
- [code_template] `ts_min_max_diff(ts_co_kurtosis(ts_backfill(ern3_pre_interval, 126), vwap, 5), 5)`
- [code_template] `ts_max_diff(ts_co_kurtosis(ts_backfill(ern3_pre_interval, 126), vwap, 5), 126)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
