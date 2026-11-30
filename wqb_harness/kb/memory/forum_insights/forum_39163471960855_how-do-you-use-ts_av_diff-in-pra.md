---
title: "How do you use ts_av_diff in practice?"
type: forum_insight
permalink: memory/forum_insights/forum_39163471960855_how-do-you-use-ts_av_diff-in-pra
item_id: 39163471960855
votes: 0
tags: [forum, general]
---

# How do you use ts_av_diff in practice?

## Observations
- [summary] Hey everyone,

I’ve been exploring different operators and came across
`ts_av_diff(x, d)`
. From what I understand, it basically measures how far today’s value is from its recent average (like x minus the mean over the past d days, ignoring NaNs).

It feels similar to a mean-reversion type signal—positive when the value is above average and negative when it’s below.

I’m curious how people actually use this in their Alphas.

Do you usually combine it with ranking or z-scoring?

What kind of data works best with it (price, volume, fundamentals, etc.)?

Any tips on choosing the lookback period
`d`
?

Would love to hear how you guys are using it or any examples if you’re willing to share.
- [code_template] `ts_av_diff(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
