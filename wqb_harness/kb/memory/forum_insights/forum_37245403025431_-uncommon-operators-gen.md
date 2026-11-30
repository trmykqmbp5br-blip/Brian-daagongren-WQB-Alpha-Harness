---
title: "【⭐Uncommon Operators⭐】 操作符研究之generalized_rank"
type: forum_insight
permalink: memory/forum_insights/forum_37245403025431_-uncommon-operators-gen
item_id: 37245403025431
votes: 0
tags: [forum, general]
---

# 【⭐Uncommon Operators⭐】 操作符研究之generalized_rank

## Observations
- [summary] 赛季末了，最近在一直在维护自己的六维，发现一些不常见的操作符还没有使用到，所以一直在探索这些操作符的使用方法。正好坤奇老师今晚分享课提到了generalized_rank(广义排序)这个操作符，我也用这个操作符做出一个alpha,因此分享一下我对这个操作符的研究。

函数说明如下:

首先这是一个截面的操作符，可以类似rank来看，但是平台并没有对应的ts和group操作。

在函数定义中有|x_i - x_j|^m,对数学比较敏感的同学应该能发现这实际上就是计算两个数的距离，当m=1的时候是绝对值距离，m=2的时候就是常见的平方距离。此外定义中使用sign(x_i  - x_j)来判定两个点的符号，从数学的角度来说这个操作符就是计算一个点对一个集合中所有点的带符号的距离均值。

函数说明中提到当m!={0,1}的时候计算会比较耗时，那就暂时考虑这两种特殊情况，当m=0时，公式如下:

实际就是计算集合中小于x_i个数以及大于x_i个数的差值，然后再除以总数N

当m=1时,公式如下:

从这个推导可以看出当m=1的时候实际上计算的是点x_i与集合所有点的均值之差，相信到这里有的同学应该能联想到之前的模板

`{data} - group_mean({data},1,market)`

两者居然在数学意义上是等价的，而且还能省略一个操作符！！！

下面在平台上使用两个表达式做一下验证，结果也和数学推导对应的上

之前系列，欢迎大家评论点赞
https://support.worldquantbrain.com/hc/en-us/community/posts/36915505477271-%E6%93%8D%E4%BD%9C%E7%AC%A6%E7%A0%94%E7%A9%B6%E4%B9%8Btail%E5%AE%B6%E6%97%8F
- [code_template] `group_mean({data},1,market)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
