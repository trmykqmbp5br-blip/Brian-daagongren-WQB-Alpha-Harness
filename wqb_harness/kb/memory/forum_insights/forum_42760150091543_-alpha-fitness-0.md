---
title: "【经验分享】一只基本面慢信号 Alpha 从 Fitness 0.86 调到双指标达标的完整踩坑记录（含算子模版）"
type: forum_insight
permalink: memory/forum_insights/forum_42760150091543_-alpha-fitness-0
item_id: 42760150091543
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# 【经验分享】一只基本面慢信号 Alpha 从 Fitness 0.86 调到双指标达标的完整踩坑记录（含算子模版）

## Observations
- [summary] 背景

起手是一个典型的基本面慢信号：单财务字段 + 多层时序平滑，Fitness 0.93、2yr Sharpe 1.4，
卡在信号换手率过低
——死鱼一条，收益率端毫无输出。这个帖子记录从 0.86 到双指标达标的全过程。字段与具体参数已脱敏（用
`field`
、
`N`
、
`M`
等占位），但
用到的有效算子和结构模版全部保留
，方便直接套用。

核心思路框架

Fitness = Sharpe × √(|Returns| / max(Turnover, 0.125))

Fitness 卡线 ≠ 信号差，先分清是
分子端
（Sharpe/Returns 不足）还是
分母端
（换手过高）；

Sharpe 和 Fitness 常常反向运动，每次改动必须
两端同时盯
；

面板 cutoff 是
严格大于
：显示 1.58 vs cutoff 1.58 依然报错，差的是一丝不是一截。

优化路径与模版演进

阶段 1：
`ts_target_tvr_decay`
激活换手（治“死鱼”）

诊断
：慢信号换手过低 → Returns 输出不足。

方法
：套换手目标衰减外壳，把换手率“泵”到目标区间。模版：

`ts_target_tvr_decay(
rank(ts_rank(ts_mean(ts_backfill(field, N), n), m)),
lambda_min = 0, lambda_max = 5, target_tvr = T
)`

关键点
：

`target_tvr`
是双刃剑，泵过头换手惩罚吃掉全部 Fitness 收益，
落点建议 10%~30% 区间反向扫档
（高 → 低）；

`ts_backfill(field, N)`
里的 N 是隐蔽大杠杆，慢速基本面数据对回填窗口极敏感（阶段 2 详述）；

面板 decay 同步调小（5~10 量级），避免与外层平滑叠加过重。

结果
：Sharpe 1.40 → 1.52，但 Fitness 一度掉到 0.86——换手泵过头。

阶段 2：拉长
`ts_backfill`
窗口（治 Sharpe 卡线）

诊断
：换手激活后 2yr Sharpe 还差一截（0.06~0.12 量级）。

方法
：不动结构，只拉长
`ts_backfill`
的回填窗口。基本面数据更新稀疏，回填窗口直接决定信号覆盖与稳定性。实测同方向加大该窗口后 Sharpe 一次跨越阈值，代价是 Returns 稀释、Fitness 掉线，此时再回收
`target_tvr`
找平衡点。

阶段 3：
`group_rank`
行业分组排名（结构性突破）

诊断
：参数红利吃尽，各档位组合都在 Fitness 0.86~0.97 摆动。

方法
：外层
`rank`
换成
`group_rank`
，模版升级为：

`ts_target_tvr_decay(
group_rank(ts_rank(ts_mean(ts_backfill(field, N), n), m), industry),
lambda_min = 0, lambda_max`
- [code_template] `rank(ts_rank(ts_mean(ts_backfill(field, N), n), m))`
- [code_template] `ts_backfill(field, N)`
- [code_template] `group_rank(ts_rank(ts_mean(ts_backfill(field, N), n), m), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
