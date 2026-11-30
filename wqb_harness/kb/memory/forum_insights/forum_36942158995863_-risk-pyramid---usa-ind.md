---
title: "快速点亮RISK的pyramid - USA和IND已验证，其他区域也类似"
type: forum_insight
permalink: memory/forum_insights/forum_36942158995863_-risk-pyramid---usa-ind
item_id: 36942158995863
votes: 0
tags: [forum, general]
---

# 快速点亮RISK的pyramid - USA和IND已验证，其他区域也类似

## Observations
- [summary] 在处理alpha时，我们常用rank(cap)之类的方式来进行处理，而在risk中，有一个效果完全一致的field，rank(current_market_cap_usd)，可以等效替换，实测在USA和IND都可以实现，在我看来，加入cap不算混信号，同理，加入完全等效的字段也不算混信号，这个字段助我快速点亮了两个地区的risk pyramids，同时，按照这个规律，在其他区域大概率也可以实现。

如图，以USA为例，如下两张图：

cap效果

current_market_cap_usd效果

在IND也是一样，大家可自行测试
- [code_template] `rank(current_market_cap_usd)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
