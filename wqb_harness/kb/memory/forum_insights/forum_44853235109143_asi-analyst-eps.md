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

6 个算子，没有 decay、没有 hump、没有额外平滑。设置：ASI / MINVOL1M / delay 1，中性化 CROWDING，truncation 0.08，decay 0，maxTrade OFF，pasteurization ON，nanHandling ON，unitHandling VERIFY，样本 2014-01-01 至 2023-12-31。

二、两条腿分别在赚什么

第一条腿是盈利预期修正。
anl39_qepsinclxo 是剔除异常项目后的 EPS 一致预期。EPS 的原始值在不同公司之间不可比：股本、币种、会计口径都不一样。所以先用 ts_backfill(120) 补缺口，再用 ts_zscore(500) 把它变成“相对自己过去两年的偏离”，只保留修正方向和幅度，不保留绝对水平。

第二条腿是现金回报的便宜程度。
anl94_divyld_exp 是前瞻股息率预期。股息率虽然跨公司可比，但我仍然做了同样的 120 天 backfill 和时序标准化，目的是避免“结构性高股息”的公司被永久做多——只有当一个名字的预期股息率相对自己的历史偏高时，它才得分。

为什么可以相加：
两条腿此时都是无量纲的行业中性 z 分数，量纲一致，相加才是有意义的组合，而不是把两个不同单位的原始字段硬拼。之后 group_zscore(...,industry) 再把行业基准拿掉。经济上，一条腿是“盈利在改善”，另一条是“现金回报相对便宜”，前者偏质量/修正，后者偏价值/收益，相关性不高，合起来是分散而不是叠加同一个风险。

三、10 年逐年拆解：9 正 1 负，2020 贡献了全部最大回撤

年份

Sharpe

收益

换手

margin

回撤

2014

3.50

8.16%

8.26%

19.8bp

1.08%

2015

2.60

6.91%

7.75%

17.8bp

1.42%

2016

2.85

7.26%

7.61%

19.1bp

1.07%

2017

1.79

3.91%

7.27%

10.8bp

1.67%

2018

2.31

6.88%

7.52%

18.3bp

1.54%

2019

1.62

3.53%

7.22%

9.8bp

1.05%
- [code_template] `group_zscore(ts_zscore(ts_backfill(anl39_qepsinclxo,120),500),industry)`
- [code_template] `group_zscore(ts_backfill(anl94_divyld_exp,120),industry)`
- [code_template] `ts_backfill(120) 补缺口，再用 ts_zscore(500)`
- [code_template] `group_zscore(...,industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
