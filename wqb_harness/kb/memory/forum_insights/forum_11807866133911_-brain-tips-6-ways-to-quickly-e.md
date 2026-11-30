---
title: "[BRAIN TIPS] 6 ways to quickly evaluate a new dataset"
type: forum_insight
permalink: memory/forum_insights/forum_11807866133911_-brain-tips-6-ways-to-quickly-e
item_id: 11807866133911
votes: 0
tags: [forum, general]
---

# [BRAIN TIPS] 6 ways to quickly evaluate a new dataset

## Observations
- [summary] WorldQuant BRAIN has thousands of datafields for you to create alphas. But how do you quickly understand a new datafield? Here are 6 ways. Simulate the below expressions in “None” neutralization and decay 0 setting. And obtains insights of specific parameters using the Long Count and Short Count in the IS Summary section of the results.

Sr. No

Expression

Insight

1

datafield

%
coverage
, would approximately be ratio of (Long Count + Short Count in the IS Summary )/ (Universe Size in the settings)

2

datafield != 0 ? 1 : 0

Coverage
. Long Count indicates average non-zero values on a daily basis

3

ts_std_dev(datafield,N) != 0 ? 1 : 0

Frequency
of
unique
data (daily, weekly, monthly etc.).

Some datasets have data backfilled for missing values, while some do not. The given expression can be used to find the frequency of unique datafield updates by varying N (no. of days).

Datafields with a quarterly unique data frequency would see a Long Count + Short Count value close to its actual coverage when N = 66 (quarter). When N = 22 (month) Long Count + Short Count would be lower (approx. 1/3
rd
of coverage) and when N = 5 (week), Long Count + Short Count would be even lower.

4

abs(datafield) > X

Bounds
of the datafield. Vary the values of X and see the Long Count. For example, X=1 will indicate if the field is normalized to values between -1 and +1?

5

ts_median(
- [code_template] `ts_std_dev(datafield,N)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
