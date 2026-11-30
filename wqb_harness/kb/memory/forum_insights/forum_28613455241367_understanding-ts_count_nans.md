---
title: "Understanding ts_count_nans"
type: forum_insight
permalink: memory/forum_insights/forum_28613455241367_understanding-ts_count_nans
item_id: 28613455241367
votes: 0
tags: [forum, general]
---

# Understanding ts_count_nans

## Observations
- [summary] ts_count_nans(x,d) returns the number of NaN values in x for the past d days. It is helpful in leveraging missing data (NaNs) in financial ratios, which may signal informational inefficiencies or lack of consensus in the market. Stocks with more NaNs might reflect higher uncertainty or less analyst coverage, potentially leading to mispricing.Further ranking these stocks could help identify opportunities where the market has not fully priced in information.

Example:

When ratio ranked simply:

`rank(<ratio>)`

Results:

Using ts_count_nans instead of rank:

`ts_count_nans(<ratio>,days)`

Results:

Further after leveraging missing data (NaNs) the ratios can be ranked.

You need to base the choice of number of days on the frequency of the data. For daily data, you might choose days as 252 (trading days in a year) or 63 (trading days in a quarter) .

Think about
:

What will be the effect of back-filling data? Will it lead to overfitting thus making strategy less robust in OS?
- [code_template] `ts_count_nans(x,d) returns the number of NaN values in x for the past d days. It is helpful in leveraging missing data (NaNs)`
- [code_template] `rank(<ratio>)`
- [code_template] `ts_count_nans(<ratio>,days)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
