---
title: "Regular Alpha 挖矿通用技巧分享（新手友好版）"
type: forum_insight
permalink: memory/forum_insights/forum_43899964731799_regular-alpha
item_id: 43899964731799
votes: 0
tags: [forum, high_turnover, self_correlation]
---

# Regular Alpha 挖矿通用技巧分享（新手友好版）

## Observations
- [summary] 最近在 Regular Alpha 上摸爬滚打了一阵子，攒了点通用心得，不涉及什么独门秘方，就是把一些"听起来很基础、但真的影响效率"的点整理出来，希望对刚入坑或者卡瓶颈的朋友有点帮助～💡

1️⃣ 先"体检"数据集，别上来就写表达式

很多人（包括曾经的我）拿到一个数据集就开始狂写表达式，结果跑半天没一个能看。

其实更高效的做法是：
先看这个数据集的"体质"
——覆盖率够不够、缺失多不多、更新频率如何、字段是不是一堆异常值。
一个"底子好"的数据集，随便一个简单结构都容易出东西；底子差的，你调一万遍也白搭。

一句话：
选对数据集，等于成功了一半。

2️⃣ 结构越简单越好，别一上来就堆算子

我早期的通病：总觉得表达式越长越"高级"，结果又过拟合又难解释。

后来发现，
真正稳的 alpha 往往是极简结构
：一个 zscore、一个时序均值、一个分组排名，就够了。
算子越多，越容易过拟合，越不稳定。

亲测：
简单的
`zscore(字段)`
或
`ts_mean(字段, N)`
，经常比一堆嵌套算子效果还好。
✨

3️⃣ 中性化是个"隐形大杀器"

很多新人会忽略中性化设置，但其实
同一个表达式，换个中性化，指标可能天差地别

不同 region、不同数据集，最优中性化都不一样。有的偏爱 STATISTICAL，有的偏爱行业中性化。
别偷懒，多试几档，往往有惊喜。
🎯

- [code_template] `zscore(字段)`
- [code_template] `ts_mean(字段, N)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
