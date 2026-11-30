---
title: "【独立复现报告】Delta 反转模板 -ts_delta(F,3) 的 pv1 部分在本账号零幸存——附 IS 指标与提交期硬闸的区分方法（GLB/TOP3000 全 13 字段实测）"
type: forum_insight
permalink: memory/forum_insights/forum_44332063113111_-delta--ts_delta-f-3
item_id: 44332063113111
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_2y_sharpe, concentrated_weight, low_margin]
---

# 【独立复现报告】Delta 反转模板 -ts_delta(F,3) 的 pv1 部分在本账号零幸存——附 IS 指标与提交期硬闸的区分方法（GLB/TOP3000 全 13 字段实测）

## Observations
- [summary] 上周的 Delta 反转模板帖（25273502605847）给了社区一个很干净的扫描方法论：模板
`-ts_delta(A,3)`
扫 pv1(12)+model77(536)=548 个字段，按 |sharpe|>=1.2、turnover<=0.4、|margin|>=0.0009 筛出 10 条"直接可提交（prod corr 也过）"。我们按同样的模板对 pv1 部分做了独立复现，结论是
pv1 部分在我们账号零幸存
。发帖贴出全量数据，并借这个案例讨论一个更有普适性的问题：
怎么读论坛扫描帖的"可提交"结论

一、复现设置与全量结果

GLB/TOP3000、delay 1、decay 0、SUBINDUSTRY 中性化、truncation 0.08、pasteurization ON、maxTrade OFF，pv1 的 13 个 MATRIX 字段逐一跑
`-ts_delta(F,3)`
：

字段

sharpe

fitness

turnover

LOW_2Y_SHARPE

CONC

三区闸

FAIL 数

close

0.42

0.10

0.81

-0.10

0.20

F/F/F

8

high

0.33

0.07

0.76

-0.22

0.16

F/F/F

8

low

0.32

0.07

0.76

0.11

0.17

F/F/F

8

open

0.44

0.11

0.81

-0.07

0.14

F/F/F

8

vwap

0.12

0.01

0.92

-0.11

0.42

F/F/F

9

volume

-0.48

-0.11

1.20

-0.33

—

F/F/F

8

adv20

0.01

0.00

0.53

0.30

—

F/F/F

6

cap

0.48

0.12

0.80

0.15

—

F/F/F

7

returns

0.47

0.09

1.41

0.44

—

F/F/F

7

dividend

0.72

0.15

1.86

0.67

0.50

F/F/F

8

sharesout

-0.03

-0.00

0.80

0.11<
- [code_template] `ts_delta(F,3)`
- [code_template] `ts_delta(A,3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
