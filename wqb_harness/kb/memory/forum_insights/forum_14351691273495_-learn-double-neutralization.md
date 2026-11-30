---
title: "关于Learn里面的Double Neutralization的疑问"
type: forum_insight
permalink: memory/forum_insights/forum_14351691273495_-learn-double-neutralization
item_id: 14351691273495
votes: 0
tags: [forum, general]
---

# 关于Learn里面的Double Neutralization的疑问

## Observations
- [summary] https://platform.worldquantbrain.com/learn/documentation/advanced-topics/neut-users

您好，我在BRAIN platform（上面链接）看到double neutralization的教学，但是我不太理解以下内容：

alpha=group_rank(mdf_vmo, sector)-group_rank(ts_rank(mdf_com,20), sector);

group = (sector+1)*group_max(sta1_top1000c50, market) + sta1_top1000c50;

group_neutralize(alpha, densify(group))

Line 2 finds the maximum value of sta1_top1000c50 in the entire market and multiplies to the 1+ sector factor and then adds up sta1_top1000c50 on it such that you have different values for each group and then densify it. Note that the group have more clusters should be in the group_max operator. In this case, sta1_top1000c50 has more clusters than sector grouping.

请问为什么要使用 sector+1？

以及可否举出数字例子解释group_max两个分组sta1_top1000c50, market会有什么用途？

以及文中提到“group have more clusters should be in the group_max operator“的原因是什么？
- [code_template] `group_rank(mdf_vmo, sector)-group_rank(ts_rank(mdf_com,20), sector)`
- [code_template] `group_max(sta1_top1000c50, market)`
- [code_template] `group_neutralize(alpha, densify(group))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
