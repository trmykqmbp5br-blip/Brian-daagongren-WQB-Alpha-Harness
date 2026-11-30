---
title: "🔄 ts_backfill: Your Missing Data Solution in BRAIN"
type: forum_insight
permalink: memory/forum_insights/forum_33198266777367_-ts_backfill-your-missing-data
item_id: 33198266777367
votes: 0
tags: [forum, general]
---

# 🔄 ts_backfill: Your Missing Data Solution in BRAIN

## Observations
- [summary] Function & Definition

ts_backfill
intelligently fills missing values (NaN) in time series by searching backward for the most recent valid data point from the same security.

Syntax & Parameters

`ts_backfill(x, lookback=d, k=1, ignore="NAN")`

Parameters:

x
: Input time series data (factor values, prices, etc.)

lookback
: Time window to search backward (default: d days)

k
: Which recent value to use (k=1 = most recent, k=2 = second most recent)

ignore
: Value type to ignore (typically "NAN")

Operation Logic

Current value exists
→ Return original value

Current value is NaN
→ Search past
- [code_template] `ts_backfill(x, lookback=d, k=1, ignore="NAN")`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
