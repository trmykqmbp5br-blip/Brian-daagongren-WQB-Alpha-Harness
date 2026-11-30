---
title: "【 ASI地区 AI优化robust复盘】Robust Universe Sharpe/Returns + Japan"
type: forum_insight
permalink: memory/forum_insights/forum_42692435210903_-asi-ai-robust-robust-univ
item_id: 42692435210903
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_robust_universe_sharpe, low_2y_sharpe, low_margin]
---

# 【 ASI地区 AI优化robust复盘】Robust Universe Sharpe/Returns + Japan

## Observations
- [summary] 我在优化一个 ASI（MINVOL1M）的 alpha 时，IS 指标本身不错，但一直卡在
`LOW_ROBUST_UNIVERSE_SHARPE.WITH_RATIO`
：robust Sharpe 只有 IS 的 ~85%，而门槛是 90%。折腾了 18 批、130+ 个变体后，真正起作用的关键点如下。

1. 门槛是动态的：0.9 × IS Sharpe

盲目堆高 IS Sharpe，门槛会同步水涨船高。必须提升的是
比例本身
（robust/IS），而不是绝对值。

2. 关键操作：把 group 标准化从"结尾"移到"内部"（双重 group 标准化）

原始结构：

`winsorize(group_zscore(ts_sum(ts_rank(ts_zscore(ts_backfill(F, 252), 252), 60), 10), country), std=1.4)`

可行结构：

`winsorize(group_zscore(ts_sum(ts_rank(ts_zscore(group_zscore(ts_backfill(F, 252), country), 252), 20), 20), country), std=2.0)`

（F = 你的矩阵字段，country = 分组字段）

指标对比（原始 → 关键操作后）：

指标

原始

关键操作后

Sharpe

1.86

1.90

Fitness

1.18

1.21

Margin

0.001505

0.001168

Turnover

0.0673

0.0865

2Y Sharpe

2.17

2.24

Robust Sharpe

1.58

1.72

Robust/IS 比例

0.849（FAIL）

0.905（PASS）

Robust Returns 比例

PASS

PASS

Japan Sharpe

1.29

1.35

仅这一条结构改动，robust 比例就从 0.85 提到 0.91 并首次 PASS。原因：
结尾单次横截面 z-score 会"吃掉"原 universe 的横截面特性
，换到更可扩展（流动性调整）的 robust universe 后分布一变，表现就垮；而
先在时序处理之前按分组去效应（内部 group_zscore），走完时序再归一化一次
，信号跨 universe 的可迁移性大幅提升。

3. 我为什么想到这个方案（思考过程）

先确认是结构问题，不是参数问题
：做了窗口参数扫描（rank 20/60/120、sum 5/20、std 1.0/2.0、zscore 窗口…），结果怎么调，robust 比例都稳定在 0.80~0.89，参数扫不动 → 病根在结构。

查社区/本地实战复盘
：有人分享过类似卡点，结论是"按个股自身历史归一化"能大幅提升 robust 比例（75%→91%+），因为它不依赖横截面、跨宇宙天然可比。

按这个方向实测，发现它只解决一半
：把结尾的 group_zscore 换成按个股
- [code_template] `winsorize(group_zscore(ts_sum(ts_rank(ts_zscore(ts_backfill(F, 252), 252), 60), 10), country), std=1.4)`
- [code_template] `winsorize(group_zscore(ts_sum(ts_rank(ts_zscore(group_zscore(ts_backfill(F, 252), country), 252), 20), 20), country), std=2.0)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
