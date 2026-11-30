---
title: "Combined Alpha 的 normalize-winsorize 顺序如何吃掉 combo Sharpe：USA/TOP3000 实例"
type: forum_insight
permalink: memory/forum_insights/forum_41974230362135_combined-alpha-normalize-winso
item_id: 41974230362135
votes: 0
tags: [forum, low_sharpe]
---

# Combined Alpha 的 normalize-winsorize 顺序如何吃掉 combo Sharpe：USA/TOP3000 实例

## Observations
- [summary] 调 Combined Alpha 时大家通常盯 selection / 内部 PC，但很容易忽略一个更前置的旋钮：单个 alpha 进 combo 前的
`normalize`
与
`winsorize`
顺序。这个顺序错了，combo Sharpe 会被悄悄吃掉一大截。

1. winsorize 先于 normalize，而不是反过来

先
`winsorize`
截断极端值，再做
`normalize`
(zscore)，能避免少数极端 alpha 在归一化后主导 combo 权重。我之前反过来（先 normalize 再 winsorize），相当于把本来合理的跨 alpha 尺度压扁，
USA/TOP3000/D1
上 combo Sharpe 只有 0.9；调成先 winsorize 再 normalize 后回到 1.1。

2. normalize 的 group 参数决定 combo 暴露

用
`group_neutralize(industry)`
还是
`group_rank(sector)`
差别很大。有次我把
`normalize`
换成
`group_rank(sector)`
，combo 的行业暴露从 0.3 直接降到 0.1——后者把行业尺度对齐得更干净，combo 不会被某行业带着跑。

3. winsorize 用静态不如用滚动

静态
`winsorize`
的阈值在 regime 切换后会失效（2020 那种高波动年尤其明显）。换成
`ts_winsorize(..., 60)`
滚动截断，阈值跟着近期分布走，combo 在极端年的回撤明显更稳。

结论：combo 的 Sharpe 不只来自"选了哪些 alpha"，也来自"每个 alpha 进门前怎么被归一化"。这个维度被低估了。你们 combo 里 normalize / winsorize 怎么排？
- [code_template] `group_neutralize(industry)`
- [code_template] `group_rank(sector)`
- [code_template] `ts_winsorize(..., 60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
