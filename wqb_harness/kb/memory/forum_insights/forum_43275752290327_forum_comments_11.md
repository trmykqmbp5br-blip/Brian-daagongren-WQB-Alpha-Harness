---
title: "forum_comments_11"
type: forum_insight
permalink: memory/forum_insights/forum_43275752290327_forum_comments_11
item_id: 43275752290327
votes: 0
tags: [forum, low_sharpe, low_robust_universe_sharpe]
---

# forum_comments_11

## Observations
- [summary] 更新：实测 Sloan 应计 + ts_av_diff，两者在 IND 都破不了 ROB 墙

按上帖计划，我回测了 wave109（10 条 IND/TOP500，单槽串行），给社区一个阴性结果，避免大家重复踩坑：

① fundamental89 应计异象（Sloan，做空高应计）

fnd89_asset_61_11 / 41_11 / 51_11 / 62_11（应计÷总资产，level 与 ts_av_diff 动量），5 条全 FAIL

ROB 天花板仅
0.43
（asset_51_11 level），其余为 0.04~−0.24；SHARPE、2Y 更是全 FAIL

结论：IND 没有 Sloan 应计信号，与 earnings 不同源的"新破墙方向"不成立

② ts_av_diff 是否优于 ts_delta？——在 ROB 闸上
反而更差

ROA 对拍：e7 用
`ts_delta(126)`
是 ROB≥1.0 破墙解；同结构换成
`ts_av_diff(126)`
后 ROB 仅
0.08

EPS 对拍：ts_delta 历史 ROB≈0.94，ts_av_diff 这里 ROB 仅
0.26

说明论坛毛利润率帖说的"ts_av_diff 更好"只适用于个别 IS 信号，
不能推广到 ROB 闸
；IND 破墙的正确变换就是
`ts_delta(
- [code_template] `ts_delta(126)`
- [code_template] `ts_av_diff(126)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
