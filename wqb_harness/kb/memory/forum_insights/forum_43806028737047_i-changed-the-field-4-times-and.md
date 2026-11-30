---
title: "I CHANGED THE FIELD 4 TIMES AND STILL GOT 0.99 CORRELATION"
type: forum_insight
permalink: memory/forum_insights/forum_43806028737047_i-changed-the-field-4-times-and
item_id: 43806028737047
votes: 0
tags: [forum, low_sharpe, self_correlation]
---

# I CHANGED THE FIELD 4 TIMES AND STILL GOT 0.99 CORRELATION

## Observations
- [summary] TL;DR
— I needed three
non-correlated
alphas to complete a pyramid bucket.

I changed the data field four times. The pairwise correlation never dropped below
0.99

Here is the rule I extracted from it — and it cost me four rounds of simulation quota.

Context: why I needed three "different" alphas

On BRAIN, a pyramid bucket is only credited once it holds
3 submitted alphas
(region × delay × dataset category).

I was one bucket away from the next Genius level, and my bucket needed two more alphas.

The catch: all three must clear
Self-Correlation < 0.7
against each other. So they can't just be three variants of the same thing — they must be genuinely different sources of information.

Four attempts, one wall

I already had one working alpha in that bucket (a composite-score signal, IS Sharpe 1.85).

Then I tried four generations of "new" alphas:

Attempt

What I changed

Best IS Sharpe

Result

v1

Avoided
the composite structure, used plain
`ts_rank`
/
`ts_zscore`

0.24

❌ signal too weak

v2

Went back to the composite structure, but used
raw financial items
(dividends, goodwill)

0.08

❌ raw items carry no signal

v3

Composite structure +
randomly picked "score-type" fields across many datasets

0.79

❌ hit rate too low

v4

Composite structure +
locked onto the dataset of my already-working alpha

1.62

✅ two candidates cleared every check

v4 worked.
The lesson there is worth its own post:
when you alread
- [code_template] `bucket (a composite-score signal, IS Sharpe 1.85)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
