---
title: "关于ts_decay_linear的妙用"
type: forum_insight
permalink: memory/forum_insights/forum_38021301172759_-ts_decay_linear
item_id: 38021301172759
votes: 0
tags: [forum, high_turnover]
---

# 关于ts_decay_linear的妙用

## Observations
- [summary] 之前对于ts_decay_linear的使用，一直停留在降低turnover上，最近的几个alpha，给了我一些不一样的经验

我最开始得到的是右边的一个alpha，其表达式结构为

-ts_decay_linear(ts_corr(x, y), 20), 63)，但是可以看到，其turnover很低，也就是“死鱼”，我就想，是不是ts_decay_linear的关系，让他turnover这么低，于是我就把ts_decay_linear去掉，使用-ts_corr(x, y), 20)进行回测， 结果得到左边这样一个结果。

这对我来说是反直觉的，因为我一直理解ts_decay_linear只是一个降低turnover的operator，而这里，却让一个死信号活了过来，经过和AI的探讨，发现，原来我使用的x和y都是低频更新的内容，而对于这样的信号，ts_decay_linear主要起到的作用是，它提升“有效观测密度”，也就是说，在季度周期内，只要有几次ts_corr(x,y,20)有结果，最终就能形成一个连续值，也就是说，ts_decay_linear不只是可降低turnover，还能处理低频数据，让它活过来。

基于这个理论，我又在USA另外一个表达式中得到了类似的结果，表达式结构为：

ts_decay_linear(vec_max(x) - vec_min(x),  20)，左边为不带ts_decay_linear的结果，右边则是使用了ts_decay_linear后的结果

可以猜想，vec_max(x) - vec_min(x)大多数情况下，结构都为0，而通过ts_decay_linear的处理，捕捉到其中的不同值，从而形成一个连续的信号

表现如图：

同时，我认为，ts_decay_linear(vec_max(x) - vec_min(x),  d) 会是一个处理vector数据的不错的模板，欢迎大家交流心得
- [code_template] `ts_decay_linear(ts_corr(x, y), 20), 63)，但是可以看到，其turnover很低，也就是“死鱼”，我就想，是不是ts_decay_linear的关系，让他turnover这么低，于是我就把ts_decay_linear去掉，使用-ts_corr(x, y), 20)`
- [code_template] `ts_decay_linear(vec_max(x) - vec_min(x), 20)`
- [code_template] `vec_max(x) - vec_min(x)`
- [code_template] `ts_decay_linear(vec_max(x) - vec_min(x), d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
