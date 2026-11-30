---
title: "Beyond Alpha Signals: Rethinking Position Management with trade_when() operator,"
type: forum_insight
permalink: memory/forum_insights/forum_42135274014871_beyond-alpha-signals-rethinking
item_id: 42135274014871
votes: 0
tags: [forum, high_turnover]
---

# Beyond Alpha Signals: Rethinking Position Management with trade_when() operator,

## Observations
- [summary] One of the habits I developed while researching alphas was treating
`trade_when()`
as nothing more than an entry filter — only to realize that many promising alphas were being penalized by excessive turnover.

That led me to ask a different question: instead of focusing only on
when to enter
, what if we also paid attention to
how long we should continue holding?

`The common approach ; trade_when(entry_condition, alpha, 0)`

Once the entry condition disappears, the position immediately closes. While intuitive, this causes positions to open and close frequently as the signal fluctuates — increasing turnover without improving the underlying signal.

A different perspective;
Instead of an entry operator, think of
`trade_when()`
as a position lifecycle framework: That is ; Entry condition → Holding condition → Exit condition

And that leads us to  replace the hard
`0`
exit with logic based on actual signal deterioration like as shown in the example below...

`trade_when( abs(ts_delta(signal, 8)) > 0.02, alpha, exit_condition )`

Where
`exit_condition`
could be:

Z-score threshold
— exit when signal reverts toward zero

Rank threshold
— exit when rank falls below a minimum

Decayed signal
— exit when smoothed signal turns negative

Secondary confirmation
— exit when an independent signal disappears

Here are few concrete examples you can have a look on them

Example 1 — Z-score exit:

`trade_when( abs(ts_delta(signal, 8)) > 0.02, alpha, ts_zscore(signal, 20) < -0.5 )`

That simply shows the trigger >&nb
- [code_template] `trade_when(entry_condition, alpha, 0)`
- [code_template] `trade_when( abs(ts_delta(signal, 8)) > 0.02, alpha, exit_condition )`
- [code_template] `trade_when( abs(ts_delta(signal, 8)) > 0.02, alpha, ts_zscore(signal, 20) < -0.5 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
