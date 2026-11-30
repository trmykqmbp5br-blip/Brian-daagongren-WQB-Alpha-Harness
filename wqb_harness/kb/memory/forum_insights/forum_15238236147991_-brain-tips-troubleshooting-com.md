---
title: "[BRAIN TIPS] Troubleshooting common error messages"
type: forum_insight
permalink: memory/forum_insights/forum_15238236147991_-brain-tips-troubleshooting-com
item_id: 15238236147991
votes: 0
tags: [forum, general]
---

# [BRAIN TIPS] Troubleshooting common error messages

## Observations
- [summary] Here are the list of frequently encountered error messages on the Simulate page. Along with the likely cause and resolutions.

Error message

Likely cause & resolution

Attempted to use unknown variable

An unavailable variable was included within the expression. Check if your variable has a typo or if you are using the right region in the settings. Tip: Font color of data fields and operators show up as blue text, if used correctly in the expression.

Unexpected end of input

A common syntax error usually comes from missing parentheses or missing semi-colon.
Example: "rank(sales/assets" would raise this error

Expression cannot be empty

This error is often raised when users assign their alpha to a variable without actually calling it afterwards.
Example: "alpha = -ts_delta(close,5);" would raise the error but "alpha = -ts_delta(close,5); alpha" would not.

Illegal group index value, cannot exceed number of elements

To ensure high performance of platform, a check is made on group indices' values during simulation. Index values should not exceed amount of elements belonging to all indexed groups. If an error message is raised, it is likely that groups' index used in one of operators is not dense (not dense index looks like [0, 5, 8, 26, 107]). In this case, using "densify(group)" instead of "group" will help.

Illegal group index value, cannot be negative

We don't allow negative values for group index, to resolve this problem, try using densify operator.

Got invalid value for attribute "lookback", must be constant or string

This error is raised when yo
- [code_template] `ts_delta(close,5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
