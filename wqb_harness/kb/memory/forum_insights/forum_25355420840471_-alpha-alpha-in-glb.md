---
title: "【Alpha灵感】基于公司不同发展阶段的Alpha，in GLB区域"
type: forum_insight
permalink: memory/forum_insights/forum_25355420840471_-alpha-alpha-in-glb
item_id: 25355420840471
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】基于公司不同发展阶段的Alpha，in GLB区域

## Observations
- [summary] 本帖子为替代北京线下训练营的同学发送，如作者需claim著作权，请随时评论。

Alpha表达式版本1

`tmp = (group_rank(fnd72_s_pit_or_cf_q_cf_cash_from_inv_act, sector) > 0.5) * 4 + (group_rank(fnd72_s_pit_or_cf_q_cf_cash_from_fnc_act, sector) > 0.5) * 2 + (group_rank(fnd72_s_pit_or_cf_q_cf_cash_from_oper, sector) > 0.5) * 1; 2 * (tmp == 1) - (tmp == 2) - (tmp == 6)`

抽象化模板版本

tmp = (group_rank(
<fundamental_1>
,

sector) > 0.5) * 4 + (group_rank(
<fundamental_2>
, sector) > 0.5) * 2 + (group_rank(
<fundamental_3>
, sector) > 0.5) * 1;

2 * (tmp == 1) - (tmp == 2) - (tmp == 6)

Alpha表达式版本2

`((ts_rank(ts_backfill(fnd72_s_pit_or_cf_q_cf_cash_from_oper, 30), 504) > 0.5) && (ts_rank(ts_backfill(fnd72_s_pit_or_cf_q_cf_cash_from_fnc_act, 30), 504) < 0.5)) ? -ts_rank(ts_backfill(fnd72_s_pit_or_cf_q_cf_cash_from_oper, 30), 504) : ts_rank(ts_backfill(fnd72_s_pit_or_cf_q_cf_cash_from_oper, 30), 504)`

抽象化模板版本

(((ts_rank(ts_backfill({i}, 30), 504) < 0.5) && (ts_rank(ts_backfill({j}, 30), 504) > 0.5)) ? ts_rank(ts_backfill({i}, 30), 504) : -ts_rank(ts_backfill({i}, 30), 504))

目前测试了 {i
- [code_template] `group_rank(fnd72_s_pit_or_cf_q_cf_cash_from_inv_act, sector) > 0.5) * 4 + (group_rank(fnd72_s_pit_or_cf_q_cf_cash_from_fnc_act, sector) > 0.5)`
- [code_template] `group_rank(fnd72_s_pit_or_cf_q_cf_cash_from_oper, sector) > 0.5)`
- [code_template] `ts_rank(ts_backfill(fnd72_s_pit_or_cf_q_cf_cash_from_oper, 30), 504) > 0.5) && (ts_rank(ts_backfill(fnd72_s_pit_or_cf_q_cf_cash_from_fnc_act, 30)`
- [code_template] `ts_rank(ts_backfill(fnd72_s_pit_or_cf_q_cf_cash_from_oper, 30), 504) : ts_rank(ts_backfill(fnd72_s_pit_or_cf_q_cf_cash_from_oper, 30), 504)`
- [code_template] `ts_rank(ts_backfill({i}, 30), 504) < 0.5) && (ts_rank(ts_backfill({j}, 30), 504) > 0.5)) ? ts_rank(ts_backfill({i}, 30), 504)`
- [code_template] `ts_rank(ts_backfill({i}, 30), 504))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
