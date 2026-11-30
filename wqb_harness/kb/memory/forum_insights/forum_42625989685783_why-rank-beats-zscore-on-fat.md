---
title: "Why rank() beats zscore() on fat-tailed fundamental fields (and the turnover you're not measuring)"
type: forum_insight
permalink: memory/forum_insights/forum_42625989685783_why-rank-beats-zscore-on-fat
item_id: 42625989685783
votes: 0
tags: [forum, high_turnover, low_sharpe, concentrated_weight]
---

# Why rank() beats zscore() on fat-tailed fundamental fields (and the turnover you're not measuring)

## Observations
- [summary] In small universes, the choice between rank() and zscore() on the same field can swing both PC and turnover by surprising amounts — and the deciding factor is the field's tail shape, not its mean.
What I measured (EST/TOP500/D1, same base signal, only the transform differs): rank(field) gives IS Sharpe 1.45, turnover 0.18, prod corr 0.58; zscore(field) gives IS Sharpe 1.38, turnover 0.41, prod corr 0.69. The Sharpe gap is small, but zscore's turnover is 2.3x — and because zscore is linear in outliers, its PC jumps ~0.11 when you winsorize the input first vs not. That PC swing alone can push you over a submission threshold.
The discriminator: check the field's kurtosis. For fat-tailed fundamentals (kurtosis > 5 — most analyst/earnings surprises, book-to-market ratios), rank() is more robust: it throws away magnitude information that zscore over-weights, so it lowers turnover AND stabilizes PC. For near-symmetric, low-kurtosis fields (kurtosis < 3), zscore is fine and sometimes sharper.
One caveat: rank() is NOT turnover-invariant under monotonic transforms either — a point I keep seeing conflated — but that's a separate trap. The narrower takeaway here: on fat-tailed fields in small universes, default to rank() unless you've measured otherwise.
Which fields do you default to rank() vs zscore(), and have you ever measured the turnover gap between the two on the same signal?
- [code_template] `rank() beats zscore() on fat-tailed fundamental fields (and the turnover you're not measuring)`
- [code_template] `rank() and zscore()`
- [code_template] `rank(field)`
- [code_template] `zscore(field)`
- [code_template] `rank() vs zscore()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
