---
title: "[BRAIN TIPS] Demystifying Simulation Settings: Unit Handling"
type: forum_insight
permalink: memory/forum_insights/forum_17518214299799_-brain-tips-demystifying-simula
item_id: 17518214299799
votes: 0
tags: [forum, general]
---

# [BRAIN TIPS] Demystifying Simulation Settings: Unit Handling

## Observations
- [summary] What is Unit Handling?

While developing an Alpha, standardizing units is crucial for accurate calculations. BRAIN  provides an automated "Unit Handling" feature. It detects and warns about incompatible units used within operators.

Unit Handling in BRAIN

Click the "Settings" button on the upper left of the simulation page. In the fourth line, you'll find the "UNIT HANDLING" section. By default, it's set to "Verify", and no other options are available. This feature only generates warning messages and doesn't affect the testing process.

When does a warning message pop up?
🚨

A warning message surfaces when an expression uses incompatible data fields. For instance, if we try to calculate the sum of the close price and volume of the stock:

close + volume

This equation won't make sense as the units of these data fields are incompatible for direct addition.

Keep in Mind

The "Unit Handling" option detects potential mistakes in unit handling, but it might not spot all errors. For example, if we try to calculate the sum of ranked value and powered ranked value:

rank(returns)^2+rank(cap)

Here, the rank operator transforms all values from 0 to 1, skewing the distribution for the powered ranked value. As BRAIN's Unit Handling relies on the unit labels to detect inconsistencies, it can't identify this mismatch.
- [code_template] `rank(returns)^2+rank(cap)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
