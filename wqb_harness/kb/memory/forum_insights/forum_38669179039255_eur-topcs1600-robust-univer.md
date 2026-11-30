---
title: "EUR TOPCS1600的经验：解决Robust universe Sharpe / Sub-universe Sharpe / Weight concentration 问题"
type: forum_insight
permalink: memory/forum_insights/forum_38669179039255_eur-topcs1600-robust-univer
item_id: 38669179039255
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe, low_robust_universe_sharpe, concentrated_weight]
---

# EUR TOPCS1600的经验：解决Robust universe Sharpe / Sub-universe Sharpe / Weight concentration 问题

## Observations
- [summary] EUR TOPCS1600是最近新开放的炙手可热的universe。然而回测中经常遇到几个典型的问题：

Robust universe Sharpe of 0.xx is below cutoff of 0.70.

Sub-universe Sharpe of xx is below cutoff of 1.xx.

Weight concentration xx% is above cutoff of 10% on mm/dd/yyyy.

尤其对新顾问，如果只看官方文档的解释和建议，更是一头雾水。但很多做过IND region的老顾问都明白，这是由于新区的数据覆盖率不足导致的，这次的TOPCS1600也是同理。这类问题很多靠ts_backfill和group_backfill就能解决。关键是
分清到底是数据在哪个维度上覆盖率不足

1. Date Coverage不足：用ts_backfill解决

举例，imb5_score这个字段，Coverage 55%，Date coverage 100%，回测有warning “Weight is too strongly concentrated or too few instruments are assigned weight.”，表面看似乎是股票数量覆盖率不足。

但打开Visualization Chart中的Coverage Of Universe，可以看到实际覆盖率并不低（每天都在1300只股票以上），而是有特定的几天覆盖率为0。

这种情况，简单的ts_backfill就能解决这个问题：

2. 股票数量Coverage不足：用group_backfill解决

这是另一个基本面字段组合，回测报Robust universe Sharpe和特定日期Weight concentration问题。用同样的方法检查，发现时间序列上覆盖率没明显问题，但整体股票数量覆盖率较低（每天在800~1200只之间）。

尝试应用ts_backfill后，也发现并不能增加覆盖率，Robust universe Sharpe也未改善。这就需要group_backfill了。

group_backfill(alpha, country, 126)，这种方式对覆盖率提升最多，但这种回填方式较糙，未解决Robust问题：

group_backfill(alpha, subindustry, 126)，覆盖率中等提升，但这种基本面数据按照行业均值回填明显比按country回填更合理，成功解决了Robust问题：

最后应用group_backfill(alpha, group_cartesian_product(country, subindustry), 126)，取得最佳效果：
- [code_template] `group_backfill(alpha, country, 126)`
- [code_template] `group_backfill(alpha, subindustry, 126)`
- [code_template] `group_cartesian_product(country, subindustry), 126)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
