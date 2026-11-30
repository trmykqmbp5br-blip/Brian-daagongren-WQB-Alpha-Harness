---
title: "【Look-ahead leakage】ts_ operators include 'today' by default — the silent sharpe inflator you can't catch in IS (USA/TOP"
type: forum_insight
permalink: memory/forum_insights/forum_42136754416279_-look-ahead-leakage-ts_-operator
item_id: 42136754416279
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# 【Look-ahead leakage】ts_ operators include "today" by default — the silent sharpe inflator you can't catch in IS (USA/TOP

## Observations
- [summary] Most ts_ operators (ts_mean, ts_zscore, ts_rank, ts_decay_linear...) use a window
[t-w+1, t]
— meaning
today is included
. If your signal is meant to predict
next-day
return but you smooth today's return into it, you get a silent bias that inflates IS and you'll never catch it in a normal backtest.

Concrete test (USA/TOP3000/D1):
rank(ts_mean(returns, 5)) gives sharpe 1.4; the same expression with an explicit shift(-1) on the returns before smoothing gives sharpe 1.1. That 0.3 gap
is
the "today contamination" — and it survives into OS because the bias is structural, not a leak, so your edge is simply overstated, not fake.

The sneakier one:
rank(close) captures
today's
relative position, not tomorrow's. A next-day reversal needs rank(close(-1)) or an explicit shift. I've seen alphas pass every IS check at sharpe 1.4 that drop to 1.1 the moment you shift the input — and the submission still goes through because it's a bias, not a violation.

Self-check I now run:
after drafting, grep every ts_ window on a returns-class field and confirm whether the window includes today; for predictive signals, shift(-1) the input. Turnover barely moves (it's a smoothing bias, not a frequency change), so the only tell is the sharpe drop. Do you audit your ts_ windows for this, or only worry about obvious future-looking fields?
- [code_template] `rank(ts_mean(returns, 5))`
- [code_template] `rank(close)`
- [code_template] `rank(close(-1))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
