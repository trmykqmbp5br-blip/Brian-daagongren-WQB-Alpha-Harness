---
title: "A Delay-0 Checklist for WorldQuant Submissions"
type: forum_insight
permalink: memory/forum_insights/forum_37023849139095_a-delay-0-checklist-for-worldqua
item_id: 37023849139095
votes: 0
tags: [forum, general]
---

# A Delay-0 Checklist for WorldQuant Submissions

## Observations
- [summary] Use this checklist to ensure your alpha is
truly delay-0
, structurally sound, and not accidentally behaving like delay-1.

1. Data Timing Check (Most Important)

✅ All fields are
known on the same trading day

❌ No fundamentals with reporting or revision lag

❌ No fields updated after market close

Quick test:

Could this value be known before today’s trading decision?

2. Same-Day Logic Only

✅ Uses same-bar information (open, high, low, close, volume)

❌ Avoids operators that implicitly rely on yesterday’s close

`close - open`

Risky:

`ts_delta(close, 1)`
- [code_template] `ts_delta(close, 1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
