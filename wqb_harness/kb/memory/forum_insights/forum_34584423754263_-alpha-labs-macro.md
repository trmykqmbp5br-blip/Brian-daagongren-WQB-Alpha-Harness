---
title: "【Alpha模板】基于labs分析macro做出可泛化的模板"
type: forum_insight
permalink: memory/forum_insights/forum_34584423754263_-alpha-labs-macro
item_id: 34584423754263
votes: 0
tags: [forum, high_turnover]
---

# 【Alpha模板】基于labs分析macro做出可泛化的模板

## Observations
- [summary] 还记得weijie老师上课说过的一句话，一些sharp很高，turnover也很高的alpha是非常具有价值的，然后当时我就找到了下面这个alpha，并在labs上对其数据进行了分析。

本文讲的相对比较详细，建议新手务必认真读完，模板在本文的最下面，经过验证可以，在USA，GLB，EUR 三个大区都有不错的效果，至于你问我为什么没有ASI，因为我也没有这个数据集的权限。其他的数据集我相信也会有一定的效果，但是我还是十分建议你先在labs上对数据进行分析研究，而不是无脑的跑模板。

1.首先我们需要找到这样的alpha

2. 然后将其用到的字段名复制下来，在Data上搜索

3. 点击搜索后得到下面的结果

一般第一个就是你要的那个字段，之后点进去再找到下面的Visualiaze Field

4.开始分析数据

这里我们发现这个数据字段是大量的0值的，这种情况我们的ts_backfill是没有办法进行填充的，所以我们在这之前需要先 to_nan 一下  ，例 : ts_backfill(to_nan({data_filed}),60)

简单的处理之后turnover会有明显的下降，两个alpha之间唯一的区别就是有没有加to_nan，下面的图因为我改了一下decay，所以和刚找的alpha有一点点不太一样（是的，难以想象只是改了一下decay，turnover居然高了这么多）

一个简简单单的0值处理成nan，就把turnover降了一半，同时sharp和return都有一定的提升

5.发现异常值，对异常值进行处理
- [code_template] `ts_backfill(to_nan({data_filed}),60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
