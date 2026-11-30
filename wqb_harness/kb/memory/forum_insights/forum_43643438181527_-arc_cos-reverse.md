---
title: "使用arc_cos代替reverse"
type: forum_insight
permalink: memory/forum_insights/forum_43643438181527_-arc_cos-reverse
item_id: 43643438181527
votes: 0
tags: [forum, general]
---

# 使用arc_cos代替reverse

## Observations
- [summary] reverse
(或者 - ) （把负值alpha改为正值）是一个经常用到的操作符。最近发现了一个不常用的操作符
arc_cos
, 其效果和reverse差不多，也是可以把负值alpha改为正值；这样替代一下就可以多使用一个操作符，让各位的六维更有竞争力。

关于arc_cos操作符：

arc_cos(x) 是反余弦函数：它把输入 x 映射成一个角度，输出范围通常是：[0, pi]

适合什么字段：

arc_cos 最适合用于数值范围天然在：
-1 <= x <= 1 的字段
或表达式，例如：

相关系数， 概率差值，标准化后的 bounded score；某些 sentiment / confidence / similarity score
原因是数学上的 arccos(x) 只对 [-1, 1] 范围内的实数有定义

如果输入是：

x = 1

arc_cos(x) = 0

如果输入是：

x = 0
arc_cos(x) = pi / 2 ≈ 1.571

如果输入是：

x = -1
arc_cos(x) = pi ≈ 3.142

所以它的映射关系是：

x 越大，arc_cos(x) 越小
x 越小，arc_cos(x) 越大

也就是说，arc_cos 是一个单调递减变换。

为什么像 reverse

reverse(x) 的效果是：

reverse(x) = -x

它直接把方向翻过来：

高值 -> 低值
低值 -> 高值

arc_cos(x) 虽然不是简单取负号，但它也会把排序方向翻过来：

x           reverse(x)     arc_cos(x)
━━━━━━  ━━━━━━━━ ━━━━━━━━━━━━
-0.8           0.8              2.498
-0.2           0.2              1.772
0.2          -0.2              1.369
0.8          -0.8              0.644

按原始 x 排序：

0.8 > 0.2 > -0.2 > -0.8

按 arc_cos(x) 排序：

2.498 > 1.772 > 1.369 > 0.644

对应原始值就是：

-0.8 > -0.2 > 0.2 > 0.8

方向被反过来了。

所以在 alpha 里，尤其外面再套:
rank(...)
quantile(...)  n
- [code_template] `rank(...)`
- [code_template] `quantile(...)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
