---
title: "IND 区域 robust universe（ROB）闸实测：只有 ROA 与 predictive_starmine earnings 能破墙"
type: forum_insight
permalink: memory/forum_insights/forum_43275752290327_ind-robust-universe-rob
item_id: 43275752290327
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_robust_universe_sharpe]
---

# IND 区域 robust universe（ROB）闸实测：只有 ROA 与 predictive_starmine earnings 能破墙

## Observations
- [summary] 背景

在 IND/TOP500 上挖 fundamental alpha，最硬的闸不是 IS 8 闸，而是
LOW_ROBUST_UNIVERSE_SHARPE ≥ 1.0
（ROB 墙）。这里分享系统性回测结论，供同样卡在 robust universe 的朋友参考。

1. 绝大多数基本面比率动量都过不了 ROB 墙。
以下信号 IS 8 闸（LOW_SHARPE / CLUSTER / FITNESS / TURNOVER / CONC / MP）全过，但统统卡在 ROB 低于 1.0：

• EPS 动量（ts_delta(qxpspe,126)）：ROB 约 0.94

• ROE 动量（qin/qqec）：ROB 约 0.85

• 净利率动量（qin/qta）：ROB 约 0.51

• 营业利润率动量（qpdaio/qta）：ROB 约 0.46

• 毛利率动量：ROB 约 0.59

2. 唯一稳定破墙的是 ROA
（fnd94 的 qbi/qta），且是极窄的单点解：必须
`ts_delta(126) → ts_decay_linear(150) → group_rank(INDUSTRY) → ts_backfill(20)`
，改动任意一处 ROB 就会从 1.0 以上崩到 0.02 至 0.65。另一类是 predictive_starmine 的 ep / upgrade 系信号（如 ep_year2、upgrade_count）。

3. 新方向——Sloan 应计异象
（fundamental89 应计除以总资产）正在测。应计异象在美股是经典截面因子，与 earnings 不同源，可能是下一个破墙候选。回测结果出来会同步 ROB 实测值。若应计也过不了 ROB，基本可确认 IND 的 ROB 墙是「只认 earnings 与现金流类信号」的结构性限制，而非 coverage 或 transform 问题。

附：社区已验证的小技巧

毛利润率用
`ts_av_diff(field,60)`
（当前值减 60 日滚动均值）比
`ts_delta`
更稳，能消除公司固有属性干扰。

欢迎同区域（IND）的朋友补充自己破 ROB 墙的字段与表达式，一起把 FUNDAMENTAL 金字塔打通。
- [code_template] `ts_delta(qxpspe,126)`
- [code_template] `ts_delta(126) → ts_decay_linear(150) → group_rank(INDUSTRY) → ts_backfill(20)`
- [code_template] `ts_av_diff(field,60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
