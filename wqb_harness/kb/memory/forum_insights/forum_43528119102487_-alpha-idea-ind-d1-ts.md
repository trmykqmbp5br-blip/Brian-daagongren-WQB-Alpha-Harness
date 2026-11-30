---
title: "【Alpha Idea】IND/D1 时间序列算子筛选实测：ts_mean 为何不可替代"
type: forum_insight
permalink: memory/forum_insights/forum_43528119102487_-alpha-idea-ind-d1-ts
item_id: 43528119102487
votes: 0
tags: [forum, low_fitness, low_sharpe, low_robust_universe_sharpe, concentrated_weight]
---

# 【Alpha Idea】IND/D1 时间序列算子筛选实测：ts_mean 为何不可替代

## Observations
- [summary] 一句话结论：在 IND/TOP500/D1 固定同一骨架（imb5_score + densify(industry)），只替换外层时间序列算子跑了 15 个变体。结果只有 ts_mean 与 group_neutralize(sector) 两族能过 LOW_ROBUST_UNIVERSE_SHARPE。ts_mean 的价值不在提收益，而在消高频噪声、把 robust Sharpe 抬过线。

一、实验设计

固定骨架：group_rank(某TS算子(ts_backfill(imb5_score,60),120), densify(industry))

只替换外层算子；settings 固定 IND/TOP500/D1、decay=12、SUBINDUSTRY、truncation=0.08。

二、实测结果

变体 / 替换方式 / Sharpe / Fitness / ROB Sharpe

A1  ts_mean(内层120)                 1.66 / 1.35 / 1.05 PASS

A2  ts_mean(内层250)                 1.67 / 1.36 / 1.00 PASS

A3  ts_mean(内层20)                  1.63 / 1.32 / 1.04 PASS

D1  外层套 group_neutralize(sector)  1.65 / 1.34 / 1.06 PASS（最佳）

B1  外层换 ts_decay_linear           1.60 / 1.28 / 0.86 FAIL

B2  外层换 ts_rank                   1.66 / 1.28 / -0.00 FAIL

B3  外层换 ts_zscore                 1.64 / 1.29 / 0.05 FAIL

C1  分组换 subindustry               1.63 / 1.28 / 0.96 FAIL

C2  分组换 sector                    1.58 / 1.30 / 0.93 FAIL

C3  分组换 market                    1.53 / 1.24 / 0.99 FAIL

D2  整体乘 -1                       -1.65 / -1.34 / -1.06 FAIL（反向确认）

三、三条可复用结论

1）ts_mean 不可替代，且对窗口不敏感。B2(ts_rank) 的 Sharpe 1.66 与 A1(ts_mean) 完全持平，但 ROB 从 1.05 掉到 -0.00。两者收益贡献相同，差别全在 robust。ts_mean 的均值滤波把高频噪声压掉，子 universe Sharpe 才立得住。内层窗口 20→250，ROB 稳定在 1.00~1.05，无需在窗参数上做无谓搜索。

2）分组必须用 industry。subindustry / sector
- [code_template] `group_neutralize(sector)`
- [code_template] `group_rank(某TS算子(ts_backfill(imb5_score,60),120), densify(industry))`
- [code_template] `ts_mean(内层120)`
- [code_template] `ts_mean(内层250)`
- [code_template] `ts_mean(内层20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
