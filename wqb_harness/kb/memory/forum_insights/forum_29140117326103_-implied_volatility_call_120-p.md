---
title: "为什么implied_volatility_call_120/parkinson_volatility_120调整后就能过？"
type: forum_insight
permalink: memory/forum_insights/forum_29140117326103_-implied_volatility_call_120-p
item_id: 29140117326103
votes: 0
tags: [forum, general]
---

# 为什么implied_volatility_call_120/parkinson_volatility_120调整后就能过？

## Observations
- [summary] 作为初学者，我按照document里面的19-alpha-examples第一个例子进行实验：

`implied_volatility_call_120/parkinson_volatility_120`

但是并未成功，看例子的提升思路：“transformational operators on the expression improve performance”，于是查operator页面，看到transformational operators有trade_when函数，于是写成如下：

`trade_when(volume < adv20,  implied_volatility_call_120/parkinson_volatility_120, -1)`

trade_when的条件我是在论坛里面随便抄的，但是为什么我能成功，我一点头绪也没有。有没有人能帮忙分析下呢？
- [code_template] `trade_when(volume < adv20, implied_volatility_call_120/parkinson_volatility_120, -1)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
