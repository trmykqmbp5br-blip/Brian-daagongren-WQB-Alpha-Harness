---
title: "ASI 小盘一条核心检查全过的 analyst 线：EPS 预期修正 × 预期股息率，Sharpe 2.08 / margin 15.3bp，附 10 年逐年拆解与 2020 复盘"
type: forum_insight
permalink: memory/forum_insights/forum_44853235109143_asi-analyst-eps
item_id: 44853235109143
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight, self_correlation, low_margin]
---

# ASI 小盘一条核心检查全过的 analyst 线：EPS 预期修正 × 预期股息率，Sharpe 2.08 / margin 15.3bp，附 10 年逐年拆解与 2020 复盘

## Observations
- [summary] 先说结论

E56vQmXP 是 ASI / MINVOL1M / delay 1 上的一条慢速 analyst 信号：EPS 预期修正与预期股息率两条腿，各自做 500 天时序 z 分数和行业横截面 z 分数后相加。IS 全样本 Sharpe 2.08、Fitness 1.40、年化收益 5.68%、换手 7.42%、margin 15.3bp、最大回撤 5.6%；self-corr 0.54、prod-corr 0.63。核心检查全部通过，CLUSTER_TEST 1.53（限 1.58）是擦线 WARNING，Power Pool 相关性仍是 PENDING。

一、表达式与设置

`group_zscore(ts_zscore(ts_backfill(anl39_qepsinclxo,120),500),industry)
+
group_zscore(ts_backfill(anl94_divyld_exp,120),industry)`

6 个算子，没有 decay、没有 hump、没有额外平滑。设置：ASI / MINVOL1M / delay 1，中性化 CROWDING，truncation 0.08，decay 0，maxTrade OFF，pasteurization ON，nanHandling ON，unitHandling VERIFY，样本 2014
- [code_template] `group_zscore(ts_zscore(ts_backfill(anl39_qepsinclxo,120),500),industry)`
- [code_template] `group_zscore(ts_backfill(anl94_divyld_exp,120),industry)`
- [code_template] `ts_backfill(120) 补缺口，再用 ts_zscore(500)`
- [code_template] `group_zscore(...,industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
