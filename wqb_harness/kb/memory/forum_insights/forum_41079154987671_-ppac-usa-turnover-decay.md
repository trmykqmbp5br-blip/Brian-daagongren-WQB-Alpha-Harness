---
title: "[PPAC/USA] 降 Turnover 实战：从 decay 参数到操作符的三层递进策略"
type: forum_insight
permalink: memory/forum_insights/forum_41079154987671_-ppac-usa-turnover-decay
item_id: 41079154987671
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation]
---

# [PPAC/USA] 降 Turnover 实战：从 decay 参数到操作符的三层递进策略

## Observations
- [summary] 背景

最近在论坛看到不少关于降 turnover 的讨论，分享一个我自己在 USA/TOP3000/delay=1 上验证过的三层递进策略。核心思路：
先调参数，再加操作符，最后用显式控制
——每一步都验证 Fitness 下降是否可接受。

第一层：decay 参数（零代码成本）

很多人忽略了
`decay`
参数本身就是一个指数平滑器。我有一个 alpha，原始 turnover 约 0.05，设 decay=1 后 turnover 降到 0.026，Sharpe 从 1.8 提升到 2.09，Fitness 从 1.5 升到 2.39。
这是唯一一个降 turnover 同时升 Fitness 的情况

建议：先从 decay=1 开始试，逐步加到 3、5、8，观察 turnover 和 Fitness 的变化曲线。如果 decay=5 时 Fitness 开始明显下降，就停在 decay=3。

第二层：平滑操作符（ts_mean / ts_decay_exp_window）

当 decay 参数不够用时，在信号外层加
`ts_mean(signal, 5)`
或
`ts_decay_exp_window(signal, 30)`
。我的一个 options 类 alpha 用
`ts_mean()`
包裹后，turnover 从 0.12 降到 0.083，Sharpe 维持在 1.71。

关键点：
`ts_mean`
的窗口不要超过 10，否则信号衰减太严重。对于低频更新的数据集（fundamental、options），窗口 3-5 就够了。

第三层：显式 turnover 控制（ts_target_tvr_decay）

这是核武器——当上面两层都不够时使用。我的一个 alpha 用
`ts_target_tvr_decay(signal, target_tvr=0.15)`
，turnover 从 0.35 降到 0.20，Sharpe 从 1.7 降到 1.59，Fitness 反而从 1.4 升到 1.66（因为 turnover 降得足够多，惩罚减少了）。

注意：
`ts_target_tvr_decay`
对 delay=0 的信号效果有限，因为底层信号日频变化太快，平滑后容易丢失预测力。

判断阈值

我的经验法则：
每加一层平滑，如果 Fitness 下降超过 5% 而 turnover 只降了不到 0.02，这层就不值得加
。反过来，如果 turnover 降了 0.05 以上，Fitness 降 5-10% 也可以接受——因为低 turnover 的 alpha 在 OS 和提交检查中更稳定。

总结

优先调 decay 参数（零代码成本，有时还能升 Fitness）

其次加 ts_mean / ts_decay_exp_window（小幅降 turnover，保 Sharpe）

最后用 ts_target_tvr_decay（大幅降 turnover，可能略降 Sharpe）

每步验证：Fitness 降 >5% 且 turnover 降 <0.02 → 不加

欢迎交流你们的降 turnover 经验，特别是不同 region 和数据集上的差异。
- [code_template] `ts_mean(signal, 5)`
- [code_template] `ts_decay_exp_window(signal, 30)`
- [code_template] `ts_target_tvr_decay(signal, target_tvr=0.15)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
