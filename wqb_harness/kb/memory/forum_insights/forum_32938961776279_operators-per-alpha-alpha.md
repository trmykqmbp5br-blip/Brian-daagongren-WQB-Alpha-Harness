---
title: "Operators per Alpha太高?alpha你可能没写对"
type: forum_insight
permalink: memory/forum_insights/forum_32938961776279_operators-per-alpha-alpha
item_id: 32938961776279
votes: 0
tags: [forum, general]
---

# Operators per Alpha太高?alpha你可能没写对

## Observations
- [summary] 1.+,-,*,/ 加减乘除也是算operator的

2.在查看alpha详情的接口
https://api.worldquantbrain.com/alphas/{{alpha}}中regular字段下的operatorCount字段会提示你这个alpha用了多少个operator

3.减少operator的例子：

如alpha

`-(vec_avg(rsk60_last)-group_mean(vec_avg(rsk60_last), 1, bucket(rank(ts_std_dev(returns,20)),range = '0.1, 1, 0.1')))`

这个alpha 用到 2个"-"，2个"vec_avg",1个"group_mean",1个"bucket",1个"rank",1个"ts_std_dev"一共8个op

我们查看alpha详情接口也能证明是8个

我们可以优化成下面这个alpha

`A=vec_avg(rsk60_last); B=group_mean(A, 1, bucket(rank(ts_std_dev(returns,20)),range = '0.1, 1, 0.1')); alpha = B-A; //写成这个简单是形式可以容易在代码中判断是不是有“alpha = A-B”的代码直接替换成"alpha = B-A",就不用前面加"-"号 alpha`

用到 1个"-",1个"vec_avg",1个"group_mean",1个"bucket",1个"rank",1个"ts_std_dev" 一个6个op
我们使用变量，交换减数与被减数代替表达式前加"-"的方式减少了两个op

alpha详情接口也能证明是6个

4.winsorize，ts_backfill去除

来自毛老师的提示：
有时候我们可以对有这两个op的alpha去掉这两个op再进行回测，发现若指标差不多就可以去除这两个op后提交
欢迎其他大佬在评论区补充
- [code_template] `vec_avg(rsk60_last)-group_mean(vec_avg(rsk60_last), 1, bucket(rank(ts_std_dev(returns,20)),range = '0.1, 1, 0.1')))`
- [code_template] `vec_avg(rsk60_last)`
- [code_template] `group_mean(A, 1, bucket(rank(ts_std_dev(returns,20)),range = '0.1, 1, 0.1'))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
