---
title: "What to Do When Drawdowns Are Already Too High"
type: forum_insight
permalink: memory/forum_insights/forum_37023935703703_what-to-do-when-drawdowns-are-al
item_id: 37023935703703
votes: 0
tags: [forum, general]
---

# What to Do When Drawdowns Are Already Too High

## Observations
- [summary] When drawdowns are elevated, the problem is rarely the idea itself. In most cases,
returns are acceptable, but the PnL path is unstable
. At this stage, chasing higher returns usually
worsens
drawdowns. The correct objective shifts to:

Reduce drawdowns first, even if it costs some returns.

Below is a practical, structure-first approach for damage control.

1. Stop Amplifying Extremes

Large drawdowns often come from a few extreme signal values dominating PnL.

Fix:
normalize or cap immediately.

`rank(alpha)`

or

`clamp(alpha, -3, 3)`

This alone often cuts max drawdown materially.

2. Neutralize Before Optimizing

Hidden market, sector, or country exposure creates slow, grinding drawdowns.

Fix:
remove unintended bets early.

`neutralize(alpha, industry)`

If returns collapse after neutralization, the alpha was a factor bet, not a signal.
- [code_template] `rank(alpha)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
