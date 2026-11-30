---
title: "加一个算子，IS 直接崩了：signed_power 套 ts_min 的一次翻车复盘"
type: forum_insight
permalink: memory/forum_insights/forum_44564141713687_-is-signed_power-ts_
item_id: 44564141713687
votes: 0
tags: [forum, low_sharpe]
---

# 加一个算子，IS 直接崩了：signed_power 套 ts_min 的一次翻车复盘

## Observations
- [summary] 给跑顺的表达式做「量纲压缩」是我这阵子在折腾的事：字段值分布偏态重的时候，外面套一层 signed_power(x, 0.5)，把长尾往回压，直觉上是安全的操作——同号、单调、可逆。上周我在一条低频字段表达式上做了这个改造，直接把 IS 做崩了，Sharpe 从正掉到接近零的边缘，收益曲线的形状整个变样。这篇把翻车过程和反查到的机制写下来，给同样想「顺手压一下长尾」的人提个醒。
改造前的骨架大致是：字段先做时序聚合（ts_min 取窗口内最小值），再做截面处理。我的想法是 ts_min 的输出天然贴着零或者负值区，压一下长尾能让截面分布更均匀。加完 sp0.5 的第一批发出去，回测页面上最先撞进眼睛的是收益曲线「变粗」——日收益的波动幅度肉眼可见地放大，Sharpe 掉了多少反而要第二眼才看得出来。方向倒是还在，但整条曲线像被抖散了。
反查是按老办法做的：单算子隔离。把 sp0.5 摘掉，原样恢复；再把 sp0.5 单独套在字段上、不经过 ts_min，跑一版对照。两版一对比就清楚了：问题只出在「sp0.5 套在 ts_min 输出上」这个组合，单独套在字段上没事。
机制想通之后觉得这事应该一开始就想到。signed_power(x, 0.5) 在数学上是保号开方，sign(x) 乘以 |x| 的平方根。它的「压缩」只对 |x| 大于 1 的区域成立；在 0 < |x| < 1 的
- [code_template] `signed_power(x, 0.5)`
- [code_template] `signed_power(x, 0.5) 在数学上是保号开方，sign(x)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
