---
title: "【EUR/IMBALANCE】一字段的降 PC 复盘：中性化切换保住 Sharpe，universe 收窄直接翻车"
type: forum_insight
permalink: memory/forum_insights/forum_42779716945047_-eur-imbalance-pc
item_id: 42779716945047
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe, low_2y_sharpe, concentrated_weight, self_correlation]
---

# 【EUR/IMBALANCE】一字段的降 PC 复盘：中性化切换保住 Sharpe，universe 收窄直接翻车

## Observations
- [summary] 这几天一直在折腾同一条单字段模板（EUR/TOP2500/delay1），从 PROD 相关性 0.83 卡死到改成结构层设置后零 FAIL，记录一下整个过程，给同样卡 PC 的顾问参考。

起点
：表达式
`group_rank(ts_mean(ts_backfill(imb5_score, 120), 140), industry)`
，EUR/TOP2500/delay1/decay0/FAST 中性化。

IS Sharpe 2.22，Fitness 1.34，Turnover 3.1%，LOW_SHARPE/LOW_FITNESS 全 PASS

提交检查：
PROD 相关性 0.83（FAIL，阈值 0.7）
，self-corr 0.36（PASS）

第一次尝试（错误示范）：换 universe 收窄

TOP2500 → TOP400 想躲开拥挤的池子

结果：Sharpe 直接掉到
0.96
，LOW_SHARPE/LOW_FITNESS/LOW_2Y_SHARPE 全 FAIL

教训：小池子不是免费的，信号被直接掐死，这条路不通

第二次尝试（有效）：换中性化层级

表达式一个字不改，只把 FAST → SUBINDUSTRY

结果：IS Sharpe
2.22 → 1.97
，Fitness
1.34 → 1.22
，Turnover 1.9%，
所有检查零 FAIL
（SUB_UNIVERSE 1.21 过线）

信号逻辑没变，换的是承担的风险结构

这几次折腾的结论
：

PC 高优先动
结构层
（中性化层级、数据类别、信号构成），decay/truncation 只是次要杠杆——换中性化这一项就够

universe 收窄是"看起来快、实际翻车"的降 PC 手段

单字段模板本身可以过全部检查，关键是找对设置组合

同 dataset 内扫字段/算子比换类别更划算（institutions6 上 0.49 vs 0.96，同数据集差近一倍）

还在继续的
：SUBINDUSTRY 版的 PROD 相关性结果还没出（出结果后再来汇报）；2Y 档 Sharpe 只有 1.04（warning，limit 1.58）——这族信号近两年在衰减，下一步准备按"换信号构造"而不是"微调参数"来处理。

有没有人也遇到过"IS 全过、PC 卡死、换中性化就过"的情况？欢迎补充其他有效的结构层杠杆。
- [code_template] `group_rank(ts_mean(ts_backfill(imb5_score, 120), 140), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
