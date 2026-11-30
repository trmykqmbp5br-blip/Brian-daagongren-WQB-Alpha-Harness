---
title: "算术的边界感：filter、epsilon 与 NaN 的相处之道"
type: forum_insight
permalink: memory/forum_insights/forum_43789996016407_-filter-epsilon-nan
item_id: 43789996016407
votes: 0
tags: [forum, general]
---

# 算术的边界感：filter、epsilon 与 NaN 的相处之道

## Observations
- [summary] 算术的边界感：filter、epsilon 与 NaN 的相处之道

很多研究翻车，不是输在"想法"，而是死在算术边角料上：除零、无穷、NaN 传染。平台给了一批小算子，专门负责"让算式保持健康"。

先看最容易踩的三个坑：

除零
`divide(x, y)`
与
`inverse(x)`
在分母为 0 时会直接报错；官方建议
`divide(x, add(y, 0.0001))`
加一个小 epsilon，既避免了异常，也几乎不改结果。

负数的次方
`sqrt(x)`
对负数未定义，
`power(x, y)`
在 y 非整数时会丢符号；想保留符号就用
`signed_power(x, y)`
，想开方保号就用
`signed_power(x, 0.5)`
。这是"函数定义域"的提醒——先想好输入的可取值范围。

NaN 与无穷的传染
`multiply(x, y, filter=true)`
把 NaN 当 1、
`add(..., filter=true)`
把 NaN 当 0，在多数场景下是符合业务直觉的处理；
`purify(x)`
只清无穷，
`pasteurize(x)`
顺带清掉不在池内的标的。

判断类工具也别嫌小：
`is_nan`
/
`is_not_nan`
/
`is_finite`
/
`is_not_finite`
能做出"数据质量掩码"，配合
`nan_mask(x, y)`
（y 为负就把 x 置为空）可以在管道里显式地"按规则遮蔽"。

最后是工程洁癖：把口径决策写成一等公民——在哪一步清的无穷、在哪一步加的 epsilon、谁的 NaN 被容忍，都用代码注释固定下来。边界处理看似琐碎，但它是让"回测结论"与"实盘行为"一致的最隐蔽、最关键的环节之一。
- [code_template] `signed_power(x, y)`
- [code_template] `signed_power(x, 0.5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
