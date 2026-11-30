---
title: "HOW TO FIX ZERO ERROR COVERAGE"
type: forum_insight
permalink: memory/forum_insights/forum_44062711728279_how-to-fix-zero-error-coverage
item_id: 44062711728279
votes: 0
tags: [forum, general]
---

# HOW TO FIX ZERO ERROR COVERAGE

## Observations
- [summary] How to correct zero coverage length of 6 days is above the cutoff of 5 days on the WorldBrain platform:      That message means your Alpha's
data coverage has a gap that is too long
:

Zero coverage length = 6 days
Allowed cutoff = 5 days

So BRAIN is rejecting the alpha because, for at least part of the simulation, the expression produces
no usable value for 6 consecutive days

How to fix it

If your alpha contains a sparse datafield like:

`rank(my_datafield)`

try backfilling the field
before
ranking:

<
- [code_template] `rank(my_datafield)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
