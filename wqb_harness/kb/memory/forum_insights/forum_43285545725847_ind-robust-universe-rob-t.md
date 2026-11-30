---
title: "IND robust universe（ROB）墙完整字段级 taxonomy：除 ROA 与 StarMine ep 收益率外全死"
type: forum_insight
permalink: memory/forum_insights/forum_43285545725847_ind-robust-universe-rob-t
item_id: 43285545725847
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe, low_robust_universe_sharpe]
---

# IND robust universe（ROB）墙完整字段级 taxonomy：除 ROA 与 StarMine ep 收益率外全死

## Observations
- [summary] 背景

接前文《IND ROB 墙实测》（帖子 43275752290327）。我把 IND/TOP500 几乎所有主要字段家族都系统回测了一遍（ROB 闸 = LOW_ROBUST_UNIVERSE_SHARPE ≥ 1.0）。这里给出
字段级完整结论
，供卡在 robust universe 的朋友直接排雷，省去重复踩坑。

🔴 唯一破墙的两类信号（ROB ≥ 1.0）

1.
ROA 动量
（fnd94 的 qbi/qta）：必须精确
`ts_backfill(group_rank(ts_decay_linear(ts_delta(divide(fnd94_q_q_qbi,fnd94_q_q_qta),126),150),INDUSTRY),20)`
。改动任意一处（换中性化轴 / 用 ts_zscore / 用 ts_av_diff / 缩短窗口 / 换异字段）ROB 都从 ≥1.0 崩到 0.02–0.65。

2.
predictive_starmine 的 ep 收益率
：ep_next_year、ep_year2（配 star_sr_* 或 score_21、upgrade_count）。

🟢 全部 FAIL 的字段家族（ROB 实测值）

A. fnd94 其它盈利比率
：ROE(qin/qqec) 0.85、净利率(qin/qta) 0.51、营业利润率(qp
- [code_template] `ts_backfill(group_rank(ts_decay_linear(ts_delta(divide(fnd94_q_q_qbi,fnd94_q_q_qta),126),150),INDUSTRY),20)`
- [code_template] `ts_delta(126)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
