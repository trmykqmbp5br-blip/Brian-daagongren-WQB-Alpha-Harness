---
title: "[USA/D1][Short Interest][Slow+Fast Neutralized] short_interest_surprise_amount 基线 + 求建议"
type: forum_insight
permalink: memory/forum_insights/forum_39898233931927_-usa-d1-short-interest-slow-fa
item_id: 39898233931927
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, low_sub_universe_sharpe]
---

# [USA/D1][Short Interest][Slow+Fast Neutralized] short_interest_surprise_amount 基线 + 求建议

## Observations
- [summary] 大家好，我在 BRAIN 上做了一个 USA/D1 的 Short Interest 方向小实验，想请教如何把它从“可用但不够提交”推进到更强的可提交 alpha。

设置：USA / D1 / TOP3000，neutralization=Slow+Fast（SLOW_AND_FAST），FASTEXPR。

基线：rank(ts_mean(short_interest_surprise_amount, 25))

当前问题：Sharpe ~1.0-1.1、Fitness 偏低、LOW_SUB_UNIVERSE_SHARPE 常失败；换手 ~0.31 已可通过 HIGH_TURNOVER。

尝试：trade_when(volume/adv20 门控) 会降换手但通常伤 Sharpe；amount-ratio 差分也没超过基线。

想请教：如何提升 sub-universe 稳健性？以及在 Slow+Fast 约束下常用的改进套路/字段推荐？谢谢！
- [code_template] `rank(ts_mean(short_interest_surprise_amount, 25))`
- [code_template] `trade_when(volume/adv20 门控)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
