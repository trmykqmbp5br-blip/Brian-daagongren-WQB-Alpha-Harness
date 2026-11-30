---
title: "[PV-Template] 状态反转·跨行业套利"
type: forum_insight
permalink: memory/forum_insights/forum_37179484451863_-pv-template
item_id: 37179484451863
votes: 0
tags: [forum, general]
---

# [PV-Template] 状态反转·跨行业套利

## Observations
- [summary] 表达式模板：

`alpha =  zscore( ts_rank(<status/>, <d1/>))  –  zscore( ts_rank( <status/>, <d2/>) )`

状态“过热”后往往均值回复；跨行业比较可剔除宏观β。

插槽说明

<d1> / <d2> → 5/60、10/120… 控制反转强度

zscore → 横截面标准化，保证行业间可比。

实测USA, IND地区效果不错，大家可以测试下，再结合七十二变扩展到其他数据集。
- [code_template] `zscore( ts_rank(<status/>, <d1/>)) – zscore( ts_rank( <status/>, <d2/>) )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
