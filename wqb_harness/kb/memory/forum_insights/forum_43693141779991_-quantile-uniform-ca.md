---
title: "【操作符讲解】quantile下三个参数（uniform, cauchy,gaussian)的区别"
type: forum_insight
permalink: memory/forum_insights/forum_43693141779991_-quantile-uniform-ca
item_id: 43693141779991
votes: 0
tags: [forum, general]
---

# 【操作符讲解】quantile下三个参数（uniform, cauchy,gaussian)的区别

## Observations
- [summary] `quantile(x, driver=...)`
可以简单理解为两步：先根据 x 对股票进行排名，再把这个排名映射到指定的统计分布。因此 Gaussian、Cauchy 和 Uniform 的主要区别，不是谁排第一，而是排名之后每只股票会得到多大的信号值。

假设有 5 只股票：

股票

原始 x

排名

A

10

最低

B

20

较低

C

30

中间

D

40

较高

E

1000

最高

虽然 E 的值是 1000，远高于其他股票，但 quantile 首先关注的是它“排名最高”，因此可以降低原始异常值大小本身的影响。

1. Uniform：排名之间比较平均

使用：

`quantile(x, driver="uniform")`

为了方便理解，假设最终信号经过中心化，可以近似想象成：

股票

示例权重

方向

A

-0.40

做空

B

-0.20

做空

C

0.00

中性

D

+0.20

做多

E

+0.40

做多

Uniform 的特点是相邻排名之间的差距比较均匀。E 虽然排名第一，但不会因为处于最极端的位置而获得特别夸张的权重。

所以可以简单理解为：
Uniform 更重视“排名顺序”，但不会特别放大头部和尾部。

2. Gaussian：适度强调两端

使用：

`quantile(x, driver="gaussian", sigma=1)`

示意结果可能类似：

股票

示例权重

方向

A

-1.28

做空

B

-0.52

做空

C

0.00

中性

D

+0.52

做多

E

+1.28

做多

这时候 A 和 E 与中间股票的距离明显变大。

也就是说，Gaussian 不仅认为 E 应该做多、A 应该做空，还会认为：

既然 E 和 A 已经处于排名两端，那么应该给它们更强的信号。

因此 Gaussian 可以理解为一种比较折中的选择：既保留排名信息，又适度强调 extreme stocks。

3. Cauchy：强烈强调两端

使用：

`quantile(x, driver="cauchy")`

示意结果可以想象成：

股票

示例权重

方向
- [code_template] `quantile(x, driver=...)`
- [code_template] `quantile(x, driver="uniform")`
- [code_template] `quantile(x, driver="gaussian", sigma=1)`
- [code_template] `quantile(x, driver="cauchy")`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
