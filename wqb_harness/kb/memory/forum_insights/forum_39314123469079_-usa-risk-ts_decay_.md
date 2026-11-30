---
title: "【经验分享】USA risk字段回测时，关于“ts_decay_linear”操作符的一点小发现"
type: forum_insight
permalink: memory/forum_insights/forum_39314123469079_-usa-risk-ts_decay_
item_id: 39314123469079
votes: 0
tags: [forum, low_fitness, self_correlation]
---

# 【经验分享】USA risk字段回测时，关于“ts_decay_linear”操作符的一点小发现

## Observations
- [summary] 今天在回测增强一个信号比较好的二阶因子时，发现操作符“ts_decay_linear”的引入对性能提升较大并能保持PC的微小变化，在普遍PC较高的USA区 属实让人惊喜，对于后期模版的研究大家可以再深入探究下。该因子的增强过程和思路如下：

原因子表现是这样的：

这个因子本身信号还不错，在fast ppac的加持下也是可以提交的，但考虑到本人平均sharp较低，所以想“手搓”提高下，平时习惯用signed_power操作符提升性能，所以顺手就给加了这个操作符，经过几轮回测后得到了下边刚刚满足RA (sharp和fitness刚刚达标)标准的因子：

已经是RA了，不甘心就这么提交了，还能不能提高下性能呢？于是组织了一些提示词给了AI，AI提供了几种提升思路，其中加入“ts_decay_linear”操作符给了我很大启发，这个操作符是对过去X 天内的峰值位置进行线性衰减加权，使近期峰值对信号贡献更大，提高信号时效性。因子本身信号不错，但2023年的表现出现下滑，便想着使用该操作符进行性能提升（因为要维护六维的原因，先取消掉了signed_power），经过几次参数调整后得到下边可提交的RA因子：

注意：这里的参数调整尽量贴近有经济含义的数字，例如504,252,126,等，我是以22一个月的基数进行调整的，整体因子表现还行，就提交了。

从整个的信号增强过程可以看出，增加操作符“ts_decay_linear”大幅提升了性能指标sharp值从1.49提升到1.73，fitness从0.86提升到1.06，且PC值仅仅增加了0.01多点，这对USA区经常高PC的情况来说，属实是个惊喜！

模版话可以参考:group_ops(log(ts_decay_linear(ts_arg_max(X, 504),126),Neut), ts_arg_max也可以换成ts_arg_min等其他同类型操作符，我用的risk62数据集，大家有兴趣可以再扩展下。
- [code_template] `group_ops(log(ts_decay_linear(ts_arg_max(X, 504),126),Neut)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
