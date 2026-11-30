---
title: "Hump Operator"
type: forum_insight
permalink: memory/forum_insights/forum_28597627602967_hump-operator
item_id: 28597627602967
votes: 0
tags: [forum, high_turnover, low_margin]
---

# Hump Operator

## Observations
- [summary] I always get unexpected results for `hump`, so I think I'm confused as to what it exactly does and why. I understand the goal of reducing turnover, but not the logic. In the documentation flowchart it indicates a calculation of `limit` as `limit = hump * group_sum(abs(alphavalues), market)`, where my understanding is `alphavalues` and `hump` are the `x and `hump` parameters. Is that correct, and if so this means the hump limit is essentially a percentage of absolute cross-sectional sum, but what is the insight behind why we'd want to do that?

It seems `hump` operator calculates this limit, then essentially would be the same as `hump_decay(x, p=limit, relative=False)`, yes?

I've not had much luck using either of these operators to reduce turnover or improve margin, unfortunately. Some additional insights or practical tips here would be appreciated.
- [code_template] `group_sum(abs(alphavalues), market)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
