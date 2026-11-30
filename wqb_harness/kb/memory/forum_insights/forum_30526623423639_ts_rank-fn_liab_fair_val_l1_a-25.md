---
title: "ts_rank(fn_liab_fair_val_l1_a,252)"
type: forum_insight
permalink: memory/forum_insights/forum_30526623423639_ts_rank-fn_liab_fair_val_l1_a-25
item_id: 30526623423639
votes: 0
tags: [forum, general]
---

# ts_rank(fn_liab_fair_val_l1_a,252)

## Observations
- [summary] /*

HYPOTHESIS: "Fair value accounting" aims to measure and report on-going valuations of assets and liabilities. A recent increase in the fair value of liabilities may indicate a higher cost to be borne by the company in the future. This may deteriorate the company's financial health, potentially leading to lower profitability or financial distress.

IMPLEMENTATION: Using ts_rank() operator, sell stocks when there is an increase in the fair value of liabilities within a year using fundamental data.

HINT TO IMPROVE THE ALPHA: Could observing the increase over a shorter period improve accuracy?

*/

-ts_rank(fn_liab_fair_val_l1_a,252)
- [code_template] `ts_rank(fn_liab_fair_val_l1_a,252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
