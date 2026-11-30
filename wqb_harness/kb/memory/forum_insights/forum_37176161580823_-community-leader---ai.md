---
title: "【Community Leader -因子构造 💎 】AI模板+mcp实现模板跨数据集提交alpha"
type: forum_insight
permalink: memory/forum_insights/forum_37176161580823_-community-leader---ai
item_id: 37176161580823
votes: 0
tags: [forum, general]
---

# 【Community Leader -因子构造 💎 】AI模板+mcp实现模板跨数据集提交alpha

## Observations
- [summary] `ts_mean((vec_count(oth515) - ts_mean(vec_count(oth515), 15)) / ts_mean(vec_count(oth515), 75), 10)`

模板是通过gemini CLI让alpha探索oth515得出的.

后续改用了iflow.

让iflow理解alpha模板的经济学含义

结合七十二变的拓展思想 让mcp也进行这样的尝试.寻找类似经济学含义的字段或者同数据集字段.

获取的结果

这样就实现了从oth515到inst25的拓展.  由于本身alpha模板也比较简单,导致了ppc比较高.

那怎么受得了,进行下一轮优化.

因为操作符总数＞8,无法再按PPA提交了.这里看AI有些陷入局部最优解了,人工介入调整了下参数做到RA.

再进行下一轮
- [code_template] `ts_mean((vec_count(oth515) - ts_mean(vec_count(oth515), 15)) / ts_mean(vec_count(oth515), 75), 10)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
