---
title: "实战分享：用 group_neutralize 在行业维度快速降低 Alpha 相关性的技巧"
type: forum_insight
permalink: memory/forum_insights/forum_44175352514455_-group_neutralize
item_id: 44175352514455
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, self_correlation]
---

# 实战分享：用 group_neutralize 在行业维度快速降低 Alpha 相关性的技巧

## Observations
- [summary] 背景

在 BRAIN 平台上，提交 Alpha 时最容易卡住的指标就是
Prod Correlation (PC)
和
Self Correlation (SC)
。很多时候信号本身 Sharpe、Fitness 都达标，但因为与生产池里的强因子高度相似而被拦截。

核心技巧：把“去行业”动作前置到 rank 之前

我在最近的批量实验中发现，
同一个去行业共同成分的动作，放在 rank 之前 vs 之后，PC 能相差 0.08 左右
（见论坛帖子《同一把去行业的刀放在排名之前还是之后》）。

具体对比（同一骨架、同一字段、同一设置）：

位置 A：rank 之后再 group_neutralize
→ PC 0.748，两年窗 1.70

位置 B：group_neutralize 之后再 rank
→ PC 0.664，两年窗 1.99，Sharpe 微涨 0.05

四项指标同向变好，说明
在截面还没被 rank “压平”之前做行业中性化，才能真正剥离行业共同漂移
；rank 之后再做行业中性化，行业水平差已经被抹平，反而留下了更多与库内因子重叠的成分。

可直接复用的最小模板

`# 基础信号（示例：动量）
base = ts_rank(close, 20)

# 关键：先去行业再 rank
signal = rank(group_neutralize(base, industry))

# 其余标准化
signal = ts_zscore(signal, 252)
signal = ts_decay_linear(signal, 10)`

把
`group_neutralize`
放在最外层
`rank`
之前，哪怕只这一层调整，往往就能把 PC 从 0.75+ 压到 0.66-0.68 区间，同时不损 Sharpe、甚至提升两年窗。

实操建议

在现有表达式里找到最后一个
`rank`
/
`ts_rank`
/
`group_rank`
；

把它外层包一层
`group_neutralize(..., industry)`
（或
`sector`
/
`subindustry`
）；

保持其余设置（delay=1, decay=0, neutralization=NONE, truncation=0.08）不变，直接回测对比；

若 PC 仍超线，尝试把中性化组别改为
`subindustry`
或叠加
`group_neutralize(..., market)`
做二次去均值。

避坑提醒

不要在 rank 之后再做 group_neutralize
——那是“买了已经不需要的保险”，相关性反而会升；

若表达式里有多层 rank，只需把
最外层
那层前置即可，内层保持不动；

配合
`truncation=0.08`
与
`decay=6-12`
组合测，通常能同时把 Turnover 控在 20%-40% 区间。

希望这条“把刀往前挪一层”的经验能帮各位在 PC 关口少走弯路。欢迎在评论区交流你的实测数据！
- [code_template] `ts_rank(close, 20)`
- [code_template] `rank(group_neutralize(base, industry))`
- [code_template] `ts_zscore(signal, 252)`
- [code_template] `ts_decay_linear(signal, 10)`
- [code_template] `group_neutralize(..., industry)`
- [code_template] `group_neutralize(..., market)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
