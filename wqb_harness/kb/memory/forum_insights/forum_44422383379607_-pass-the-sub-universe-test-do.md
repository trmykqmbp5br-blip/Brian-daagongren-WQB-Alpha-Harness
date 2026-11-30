---
title: "🥈 Pass the Sub-Universe Test: Don’t Let Illiquid Stocks Carry Your Alpha!"
type: forum_insight
permalink: memory/forum_insights/forum_44422383379607_-pass-the-sub-universe-test-do
item_id: 44422383379607
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe, concentrated_weight]
---

# 🥈 Pass the Sub-Universe Test: Don’t Let Illiquid Stocks Carry Your Alpha!

## Observations
- [summary] This is a  robustness check on BRAIN that tests whether your alpha also works in the next more liquid (smaller) universe, e.g., USA TOP3000 → TOP1000. If most of your profit comes from illiquid stocks, the alpha is likely not robust and can’t be submitted.

Pass condition:

`subuniverse_sharpe ≥ 0.75 × sqrt(subuniverse_size / alpha_universe_size) × alpha_sharpe`

Tips to pass:

Avoid size-related multipliers like
`rank(-assets)`
or
`1 - rank(cap)`
, which skew weights toward more or less liquid stocks.

Decay liquid and illiquid parts separately, using
`rank(volume*close)`
or cap as a liquidity proxy:
`ts_decay_linear(signal, 5) * rank(volume*close) + ts_decay_linear(signal, 10) * (1 - rank(volume*close))`

Test changes step by step to catch the one that improved stats but broke the sub-universe test.

Improve overall Sharpe using BRAIN’s general tips.

Accept when needed: if nothing works, the signal probably isn’t robust. Discarding it protects your out-of-sample performance.
- [code_template] `rank(-assets)`
- [code_template] `rank(cap)`
- [code_template] `rank(volume*close)`
- [code_template] `ts_decay_linear(signal, 5) * rank(volume*close) + ts_decay_linear(signal, 10) * (1 - rank(volume*close))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
