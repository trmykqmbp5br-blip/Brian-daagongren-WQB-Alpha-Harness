---
title: "ts_min_max_cps 与 ts_min_max_diff 反转因子可减少一个op的使用"
type: forum_insight
permalink: memory/forum_insights/forum_41449841936663_ts_min_max_cps-ts_min_max_diff
item_id: 41449841936663
votes: 0
tags: [forum, general]
---

# ts_min_max_cps 与 ts_min_max_diff 反转因子可减少一个op的使用

## Observations
- [summary] ts_min_max_diff(x, d, f = 0.5) 定义是 Returns x - f * (ts_min(x, d) + ts_max(x, d)). If not specified, by default f = 0.5
ts_min_max_cps(x, d, f = 2) 定义是 Returns (ts_min(x, d) + ts_max(x, d)) - f * x. If not specified, by default f = 2
从公式可以发现ts_min_max_diff是从当前值出发，往区间中心回撤一半的距离，而ts_min_max_cps是从区间跨度出发，再扣掉两倍当前值。
当这两个op都使用默认的f参数时，同时x = 0.5*((ts_min(x, d) + ts_max(x, d)))时，2者是互为相反数的，即reverse(ts_min_max_diff()) = ts_min_max_cps()，反之一样。
实际回测中，发现很多alpha都是这种情况，所以大家如果有这样的因子时，不妨把reverse去掉，换成另一个op试试。
- [code_template] `ts_min_max_diff(x, d, f = 0.5) 定义是 Returns x - f * (ts_min(x, d) + ts_max(x, d))`
- [code_template] `ts_min_max_cps(x, d, f = 2) 定义是 Returns (ts_min(x, d) + ts_max(x, d))`
- [code_template] `ts_min(x, d) + ts_max(x, d)))时，2者是互为相反数的，即reverse(ts_min_max_diff()) = ts_min_max_cps()`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
