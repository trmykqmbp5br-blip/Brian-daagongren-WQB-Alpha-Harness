---
title: "PROD CORRELATION < 0.7 实战复盘:mm 结构如何把 corr 从 0.86 压到 0.67"
type: forum_insight
permalink: memory/forum_insights/forum_42659822656663_prod-correlation-0-7-mm
item_id: 42659822656663
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, self_correlation]
---

# PROD CORRELATION < 0.7 实战复盘:mm 结构如何把 corr 从 0.86 压到 0.67

## Observations
- [summary] PROD CORRELATION < 0.7 实战复盘:mm 结构如何把 corr 从 0.86 压到 0.67

提交时最让人头秃的检查项之一就是 PROD_CORRELATION(与生产组合的相关性),阈值为 0.7。最近做了一轮专项优化,把一个 prod corr 0.856 的基准 alpha 压到了 0.666 且零 FAIL,把过程沉淀成几个可复用的结论,分享给大家。

背景

基准 alpha(基于机构卖方持仓计数类字段)指标不差:sharpe 1.76 / fitness 1.41 / turnover 0.16,但 EMEA 0.75、SUB_UNIV 0.98、CLUSTER 1.47 都踩线,prod corr 高达 0.856。任务是全部转 PASS 并把 corr 压到 0.7 以下。

关键发现 1:"mm 结构"是降 corr 的黄金模板

把字段构造从"计数类"换成:

`ts_max_diff(ts_backfill(X,22),W) - ts_av_diff(ts_backfill(X,22),W)`

(即"滚动窗口极值差 − 滚动窗口均值差",简称 mm 结构)作用于
股息率类字段
时,效果惊人:

Turnover:0.162 →
0.036
(一个数量级的下降)

EMEA:0.75 →
1.27

SUB_UNIV:0.98 →
1.68

CLUSTER:1.47 →
1.73

prod corr:0.856 → 0.666

同样的信息含量,换一种字段构造,corr 直接掉了 0.19——字段结构对相关性的影响远大于外层平滑。

关键发现 2:group 维度是关键旋钮

对同一信号测试了 sector / industry / subindustry / country / market 五种分组,结论:

group

CLUSTER

备注

sector

1.45 ⚠️

EMEA 过但 CLUSTER 不达标

industry

1.73 ✅

唯一 CLUSTER 达标 + 0 FAIL

subindustry

1.31 ⚠️

AMER 崩

country

1.21 ⚠️

2Y 过但 CLUSTER/AMER 差

market

1.30 ⚠️

全面踩线

industry 分组 + CROWDING 中性化 + TOP3000 是这个信号类的甜点区。

关键发现 3:中性化必须用 CROWDING

同样的信号在 REVERSION_AND_MOMENTUM / STATISTICAL 中性化下全部崩掉,只有 CROWDING 能同时保住 CLUSTER 和区域 Sharpe。这提醒我们:
降 corr 不只是换字段,中性化与 universe 的组合也要跟着重配

关键发现 4:接受"结构性 WARNING"

零 FAIL 方案仍然保留了 AMER 0.86 / 2Y 1.12 两个 WARNING。穷举了 group × decay(6-40)× 窗口(250-480)× 中性化(4 种)× universe(4 个)× truncation 后,结论是:
没有任何单配置能同
- [code_template] `ts_max_diff(ts_backfill(X,22),W) - ts_av_diff(ts_backfill(X,22),W)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
