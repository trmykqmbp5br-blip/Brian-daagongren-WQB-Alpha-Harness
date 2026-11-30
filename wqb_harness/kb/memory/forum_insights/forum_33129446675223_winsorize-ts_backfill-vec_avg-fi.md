---
title: "winsorize(ts_backfill(vec_avg(fieldA/fieldB), 120), std=4) 和 winsorize(ts_backfill(vec_avg(fieldA), 120), std=4) / winso"
type: forum_insight
permalink: memory/forum_insights/forum_33129446675223_winsorize-ts_backfill-vec_avg-fi
item_id: 33129446675223
votes: 0
tags: [forum, general]
---

# winsorize(ts_backfill(vec_avg(fieldA/fieldB), 120), std=4) 和 winsorize(ts_backfill(vec_avg(fieldA), 120), std=4) / winso

## Observations
- [summary] winsorize(ts_backfill(vec_avg(fieldA/fieldB), 120), std=4)

和

winsorize(ts_backfill(vec_avg(fieldA), 120), std=4) /  winsorize(ts_backfill(vec_avg(fieldB), 120), std=4)
是否有区别呢，我实验了两个下来 跑出的PNL 曲线是一样的，但是还是想问一下个位大佬，这个有很大的区别吗
- [code_template] `winsorize(ts_backfill(vec_avg(fieldA/fieldB), 120), std=4) 和 winsorize(ts_backfill(vec_avg(fieldA), 120), std=4)`
- [code_template] `winsorize(ts_backfill(vec_avg(fieldB), 120), std=4)`
- [code_template] `winsorize(ts_backfill(vec_avg(fieldA/fieldB), 120), std=4)`
- [code_template] `winsorize(ts_backfill(vec_avg(fieldA), 120), std=4) / winsorize(ts_backfill(vec_avg(fieldB), 120), std=4)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
