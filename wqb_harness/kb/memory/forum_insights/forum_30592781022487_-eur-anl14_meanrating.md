---
title: "关于EUR区域中anl14_meanrating字段的讨论"
type: forum_insight
permalink: memory/forum_insights/forum_30592781022487_-eur-anl14_meanrating
item_id: 30592781022487
votes: 0
tags: [forum, general]
---

# 关于EUR区域中anl14_meanrating字段的讨论

## Observations
- [summary] 在批量回测的时候发现了没见过的PnL表：

从2020-2-13号以后变平了，我以前只见过前段是平的，第一次见后段是平的
它的表达式是：

`group_neutralize(-ts_zscore(winsorize(ts_backfill(anl14_meanrating, 120), std=4), 120),densify(industry))`

我考虑可能是该字段在某年后停止了更新

使用单字段、neut = None、decay = 0的设置进行回测后，结果显示2020年后仍有数据

之后发现是因为ts_zcore（anl14_meanrating， d）导致后段是平的，而使用zscore并不会。

zscore是衡量数据与均值的偏离程度，单位是标准差，是某只股票同其他universe比；

ts_zscore则是和该股票的历史相比，ts_zscore = (x - ts_mean)/ts_std_dev;

所以PnL后段走平，说明x = ts_mean(m, d)，该值与过去d天均值相等

使用ts_std_dev(anl14_meanrating, 250)!=0?1:0，测得2020的longCount显著下降，2021-2023则没有longCount

我尝试调整参数d，当d=1000时，PnL没有走平了，说明在2023-1-16号的四年前该字段仍在更新；当d=750时，PnL又有小段走平，说明在2023-1-16号的三年前数据停止了更新。

这说明anl14_meanrating在2019年的某天停止了更新，该字段来自Analyst14，描述是：评分的均值

综上，这个字段走平的原因是：在2019年的某天，分析师停止了针对EUR区域股票的某项评分。

一些小疑问：

这是否说明该字段对consultant完全失去了价值，因为它停止更新后，样本外数据会很差。

该字段可能是关于什么的评分呢？我测试的TOP2500，即流动性最好的2500只股票，一个评价优秀股票池的评分存在了很多年，应该是一个很有价值的指标，但是在2019年后却消失了，会是什么原因导致的呢？

刚成为顾问不久，对BRAIN还在探索中，在POST中可能出现的错误和问题，希望各位顾问指正！一起讨论！

LOVE&PEACE :D)
- [code_template] `group_neutralize(-ts_zscore(winsorize(ts_backfill(anl14_meanrating, 120), std=4), 120),densify(industry))`
- [code_template] `ts_mean(m, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
