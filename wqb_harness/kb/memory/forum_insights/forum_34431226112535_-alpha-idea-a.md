---
title: "【Alpha Idea】 阅读论坛A股换手率类因子文章，用横截面因子实现Alpha"
type: forum_insight
permalink: memory/forum_insights/forum_34431226112535_-alpha-idea-a
item_id: 34431226112535
votes: 0
tags: [forum, high_turnover]
---

# 【Alpha Idea】 阅读论坛A股换手率类因子文章，用横截面因子实现Alpha

## Observations
- [summary] 使用平台上的因子，pv27_as_dq_turn：It refers to the turnover rate, high volume means high liquidity

阅读
【Alpha灵感】A股换手率类因子
和华泰单因子测试之换手率类因子论文原文，得知对于换手率类因子来说，用5 天左右长度的样本期能使回归测试中因子表现达到最佳。

构建表达式：

-ts_mean(vec_avg(pv27_as_dq_turn), 5)

-ts_std_dev(vec_avg(pv27_as_dq_turn), 5)

-ts_mean(vec_avg(pv27_as_dq_turn), 5) / ts_mean(vec_avg(pv27_as_dq_turn), 500) - 1

-ts_std_dev(vec_avg(pv27_as_dq_turn), 5) / ts_std_dev(vec_avg(pv27_as_dq_turn), 500) - 1

setting：

模拟表现：

`-ts_mean(vec_avg(pv27_as_dq_turn), 5)`

`-ts_std_dev(vec_avg(pv27_as_dq_turn), 5)`

`-ts_mean(vec_avg(pv27_as_dq_turn), 5) / ts_mean(vec_avg(pv27_as_dq_turn), 500) - 1`

`-ts_std_dev(vec_avg(pv27_as_dq_turn), 5) / ts_std_dev(vec_avg(pv27_as_dq_turn), 500) - 1`
- [code_template] `ts_mean(vec_avg(pv27_as_dq_turn), 5)`
- [code_template] `ts_std_dev(vec_avg(pv27_as_dq_turn), 5)`
- [code_template] `ts_mean(vec_avg(pv27_as_dq_turn), 5) / ts_mean(vec_avg(pv27_as_dq_turn), 500)`
- [code_template] `ts_std_dev(vec_avg(pv27_as_dq_turn), 5) / ts_std_dev(vec_avg(pv27_as_dq_turn), 500)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
