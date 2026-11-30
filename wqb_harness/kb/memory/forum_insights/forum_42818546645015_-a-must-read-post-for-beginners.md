---
title: "{A MUST READ POST FOR BEGINNERS AND ALSO OLD CONSULTANTS} Three Underused Operators Worth Testing in Your Alphas"
type: forum_insight
permalink: memory/forum_insights/forum_42818546645015_-a-must-read-post-for-beginners
item_id: 42818546645015
votes: 0
tags: [forum, general]
---

# {A MUST READ POST FOR BEGINNERS AND ALSO OLD CONSULTANTS} Three Underused Operators Worth Testing in Your Alphas

## Observations
- [summary] Most WorldQuant users reach for the familiar operators first. But some of the less-used operators can unlock very different alpha structures—especially when you think about
information freshness, state changes, and cross-sectional disagreement

Here are three operators I think deserve more attention:

1.
`days_from_last_change(x)`
— Measure Information Age

This operator tells you
how many days have passed since
`x`
last changed

That makes it particularly interesting for event-driven and fundamental data.

For example:

`Last_earnings_date = days_from_last_change(ern2_earnrelease_d1_calendar_prev);

alpha = rank(operating_income/cap);

trade_when(Last_earnings_date == 0, alpha, -1)`

Instead of continuously trading on a fundamental signal, we only update the position when the earnings-release variable changes.

2.
`last_diff_value(x, d)`
— Recover the Previous State

`last_diff_value(x, d)`
returns the most recent value of
`x`
during the previous
`d`
days that is
different from today's value

For example:

`last_diff_value(eps, 63)`

This can be more informative than simply looking at today's EPS.

You can construct a change signal:

`eps_change = eps - last_diff_value(eps, 63);
alpha = rank(eps_change);`

Now you're measuring the
revision relative to the previous distinct state
, rather than treating every day in a flat EPS period as a new observation.

This is particularly useful for datasets that remain unchanged for many days and then jump to a new value.

Think of it as:

`current state → previous state → state transition`

That perspective can produce very different signals from conve
- [code_template] `rank(operating_income/cap)`
- [code_template] `trade_when(Last_earnings_date == 0, alpha, -1)`
- [code_template] `rank(eps_change)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
