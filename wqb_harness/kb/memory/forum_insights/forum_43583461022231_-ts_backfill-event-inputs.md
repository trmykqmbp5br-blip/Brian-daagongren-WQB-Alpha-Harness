---
title: "【排错经验】ts_backfill不支持event inputs 不是一刀切：两步定位毒字段"
type: forum_insight
permalink: memory/forum_insights/forum_43583461022231_-ts_backfill-event-inputs
item_id: 43583461022231
votes: 0
tags: [forum, low_sharpe]
---

# 【排错经验】ts_backfill不支持event inputs 不是一刀切：两步定位毒字段

## Observations
- [summary] # 【排错经验】"ts_backfill does not support event inputs" 不是一刀切：两步定位毒字段

在 2026-09-18 批次的真实记录里，同一批 8 个表达式有 6 个报了
`ts_backfill does not support event inputs`
的错误。逐字段隔离后发现：报错不是"这招对事件字段全都不行"，而是
某一个特定字段
在捣鬼。

## 报错是字段特定的，不是结构特定的

- 一个数值季值标量字段
`vec_avg`
之后接
`ts_backfill(..., 60)`

跑通出结果
（该式 Sharpe 0.72）。同一字段做
`vec_avg`
再回填是合法路径。

- 真正让那批 6 个 ERROR 全部连坐的元凶，是分母上的两个
带季节维度的多值字段
（
`stddev_estimate_eps_annual12_3`
/
`stddev_four_weeks_prior_eps_annual12_3`
）。这类字段是强 event，
`ts_backfill`
直接拒收。

## 两步定位法（成本极低）

1.
收到该报错，先别把整个思路扔掉
。把报错表达式拆成单字段探测式：
`ts_backfill(vec_avg(FIELD), 60)`
一次只测一个字段。

2. 谁报错谁就是毒字段。
先做
`vec_avg`
/
`vec_choose(x, nth=0)`
这类 vector 萃取取标量，再进
`ts_backfill`
——标量化之后回填是合法的；仍然拒收的，就是带季节维度的强 event 字段，直接换字段。

## 关键教训

- VECTOR / event 字段
必须
先经过 vector 操作符取成标量，才能进任何二元运算和
`ts_backfill`

- 一批 8 式里一个毒字段就能让 6 式全部 ERROR——
先逐字段隔离，再评估结构
，是唯一能区分"结构不行"和"字段不行"的方式。

- 判别标准：同一结构换字段能跑出结果，说明结构本身没问题；换了 2-3 个字段仍然全军覆没，才考虑结构问题。
- [code_template] `ts_backfill(..., 60)`
- [code_template] `ts_backfill(vec_avg(FIELD), 60)`
- [code_template] `vec_choose(x, nth=0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
