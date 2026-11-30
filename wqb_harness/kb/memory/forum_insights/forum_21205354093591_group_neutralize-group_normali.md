---
title: "group_neutralize & group_normalize 的理解"
type: forum_insight
permalink: memory/forum_insights/forum_21205354093591_group_neutralize-group_normali
item_id: 21205354093591
votes: 0
tags: [forum, general]
---

# group_neutralize & group_normalize 的理解

## Observations
- [summary] 在group_neutralize对于group_normalize的描述：

In normalize,

every element is subtracted
by

mean of all values of all instruments on that day
In group_neutralize, element is subtracted by mean of all values of the group of instruments that it belongs on that day.

Examples:

group_neutralize
: If values of field x on a certain date for 10 instruments is [3,2,6,5,8,9,1,4,8,0] and first 5 instruments belong to one group, last 5 belong to other, then mean of first group = (3+2+6+5+8)/5 = 4.8 and mean of second group = (9+1+4+8+0)/5 = 4.4. Subtracting means from instruments of respective groups gives [3-4.8, 2-4.8, 6-4.8, 5-4.8, 8-4.8, 9-4.4, 1-4.4, 4-4.4, 8-4.4, 0-4.4] = [-1.8, -2.8, 1.2, 0.2, 3.2, 4.6, -3.4, -0.4, 3.6, -4.4]

group_normalize
: If for a certain date, values of x over certain 6 instruments are [4,-5,6,-8,1,0]. First 3 instruments are of group1 and last 3 of group2. Sum of absolute values of group1 and group2 are 15 and 9
group_normalize(x, group, constantCheck=False, tolerance=0.01, scale=2) = [2*4/15,- 2*5/15, 2*6/15,- 2*8/9, 2*1/9, 2*0/9]

按照例子，gourp_normalize应该
devided
by
mean of all absolute values of the group of instruments that it belongs on that day。
- [code_template] `group_normalize(x, group, constantCheck=False, tolerance=0.01, scale=2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
