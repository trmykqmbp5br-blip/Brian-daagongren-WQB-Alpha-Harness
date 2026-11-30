---
title: "使⽤chatgpt构建指定类别的alpha"
type: forum_insight
permalink: memory/forum_insights/forum_36712141891991_-chatgpt-alpha
item_id: 36712141891991
votes: 0
tags: [forum, general]
---

# 使⽤chatgpt构建指定类别的alpha

## Observations
- [summary] 由于点塔的需要，想点亮ASI D1 MINVOL1M的sentiment类型，选择了覆盖率80%的

snt27_relpopularity1_30字段，试着通过chatgpt构建可提交的alpha，这个字段是vector类型，描述

为Relative popularity calculated with alpha=1

在chatgpt中输⼊提⽰语：worlquant⾥有⼀个字段叫snt27_relpopularity1_30，字段类型是vector，

平台解释是Relative popularity calculated with alpha=1，请进⼀步解释其内容

输出内容较多，简要结论是“该字段很可能 不只是给出⼀个整体“流⾏度分数”，⽽是 将流⾏度按某

种维度拆成多个分量/维度”

因为是vector类型，⾸先要挑选vector操作符，所以再次输⼊提⽰语，让其推荐操作符，提⽰语为：这

个vector使⽤vec_min还是vec_max还是vec_avg好

输出内容显⽰：想抓 事件爆发 / attention spike → short reversal 或 long breakout，使⽤

vec_max；想做 稳定趋势跟随型 alpha，使⽤vec_avg；想寻找 冷热⻔轮动、价值挖掘，使⽤

vec_min

这⾥我选择了vec_min，即使⽤vec_min(snt27_relpopularity1_30)

再输⼊提⽰语：我使⽤vec_min(snt27_relpopularity1_30)，怎么在这基础上构建⼀个可提交的alpha

输出内容⾥推荐了多个alpha

逐个尝试后，发现结合ts_arg_max和ts_min两个操作符⼀起使⽤，达到了ppa提交标准，chatgpt的

解释是这个 Alpha 寻找那些过去⼀年中⻓期“冷⻔”，但最近 5 天⾥开始出现关注度回升迹象的股

票，试图捕捉情绪修复型上涨机会。
- [code_template] `vec_min(snt27_relpopularity1_30)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
