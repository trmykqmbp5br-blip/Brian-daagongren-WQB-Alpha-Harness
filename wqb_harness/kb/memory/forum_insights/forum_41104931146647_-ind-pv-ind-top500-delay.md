---
title: "【IND/PV】单字段筛选记录：IND/TOP500/delay=1 PV 数据集 10+ 字段实测定量对比"
type: forum_insight
permalink: memory/forum_insights/forum_41104931146647_-ind-pv-ind-top500-delay
item_id: 41104931146647
votes: 0
tags: [forum, low_fitness, low_sharpe, concentrated_weight]
---

# 【IND/PV】单字段筛选记录：IND/TOP500/delay=1 PV 数据集 10+ 字段实测定量对比

## Observations
- [summary] 最近在 IND/TOP500/delay=1 下对 PV 数据集（pv1）做了一轮系统性单字段筛选，记录实测结果供参考。

设置基线：
EQUITY/IND/TOP500/delay=1/decay=0/INDUSTRY neutralization/truncation=0.08/pasteurization=ON/nanHandling=ON/language=FASTEXPR（最佳结果单独使用 decay=4）

测试框架：

`winsorize(ts_backfill(field, 120), std=4)`
→ 各算子组合

测试过的字段（10+）：
returns, split, cap, high, volume, close, sharesout, adv20, vwap, dividend

结果概览：

大部分单字段表达式 Sharpe 为负值

returns 是少数有效字段：
`reverse(log(winsorize(ts_backfill(returns, 120), std=4)))`
→
Sharpe 1.82, Fitness 0.59

adv20 在
`ts_kurtosis(ts_delta(...), 504)`
组合下得到 Sharpe 0.80

dividend 在
`ts_product`
下得到 Sharpe 0.43

其余字段（split, cap, high, volume, close, sharesout, vwap）均未产生正 Sharpe

几个观察：

简单表达式优于复杂嵌套
— 最佳结果反而来自最简单的
`reverse(log(returns))`
，多层嵌套（如 ts_ir(ts_quantile(...))）全部负 Sharpe。

Fitness 是瓶颈
— 即使 Sharpe 1.82，Fitness 仅 0.59（需 ≥1 才能提交），说明 IND/PV 的信号稳定性不足。

数据源切换比算子优化更有效
— 相同基线设置（delay=1, decay=0, INDUSTRY neut, trunc=0.08）下切到 fundamental94 后，用 trade_when 模式做到了 Sharpe 2.25 / Fitness 2.06，说明 IND 区域的数据集选择比算子技巧更重要。

待测方向：
truncation 参数尚未充分测试（目前固定 0.08），后续准备测 0.2/0.5；以及将有效字段（returns）与 fundamental 字段组合使用。

欢迎交流 IND 区域的经验，特别是哪些数据集在 IND 上信号质量较好。
- [code_template] `winsorize(ts_backfill(field, 120), std=4)`
- [code_template] `winsorize(ts_backfill(returns, 120), std=4)))`
- [code_template] `ts_kurtosis(ts_delta(...), 504)`
- [code_template] `ts_ir(ts_quantile(...))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
