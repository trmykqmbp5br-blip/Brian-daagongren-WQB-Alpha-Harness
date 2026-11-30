---
title: "【Alpha灵感】Template：小而稳"
type: forum_insight
permalink: memory/forum_insights/forum_25274425009687_-alpha-template
item_id: 25274425009687
votes: 0
tags: [forum, high_turnover]
---

# 【Alpha灵感】Template：小而稳

## Observations
- [summary] 中文论坛里有过一篇文章“【Alpha灵感】基于量小换手率和量稳换手率的组合优化”，读后我找到了一个alpha idea，做多low turnover & low volatility of turnover的股票。效果不错（下图为GLB效果）：

从中我们可以抽象出一个Template：- A * ts_std_dev(A, 30)，我称其为“小而稳”（时间参数可根据Dataset/Datafield调整）。通过遍历pv1, model77两个dataset共计12+536=548个datafield，筛选只显示sharp>1.25的alpha，发现有7个alpha有希望提交（下图红色）。

经简单修改，我提交了两个alpha：

1.

2.

目前只跑了pv1, model77两个dataset，相信该Template同样可以泛化到其他dataset！
- [code_template] `ts_std_dev(A, 30)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
