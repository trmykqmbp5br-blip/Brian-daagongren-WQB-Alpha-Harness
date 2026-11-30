---
title: "使用tail(group_zscore(x,industry), lower=-1.1, upper=1.1, newval=0)有效降低PC"
type: forum_insight
permalink: memory/forum_insights/forum_42359440646551_-tail-group_zscore-x-industry
item_id: 42359440646551
votes: 0
tags: [forum, self_correlation, low_margin]
---

# 使用tail(group_zscore(x,industry), lower=-1.1, upper=1.1, newval=0)有效降低PC

## Observations
- [summary] 有些表达式虽然达到了RA提交标准，但无奈PC过高无法提交。在表达式外层增加了tail operator, PC从原来的0.77降到0.68，成功提交RA. 顺带也用上了tail这个相对少用的操作符。

原表达式：group_zscore(x,industry)

带TAIL表达式：tail(group_zscore(x,industry), lower=-1.1, upper=1.1, newval=0)

1.tail 和 winsorize 的区别：

tail(x, lower=-1.1, upper=1.1, newval=0)

含义是：当 x 落在 [-1.1, 1.1] 这个中间区间时，把它替换成 0；当 x < -1.1 或 x > 1.1 时，保留原值。所以它是“只保留两端尾部强信号”。

而 winsorize(x, std=...) 通常是压缩极端值：极端过大的值会被截到上限，极端过小的值会被截到下限，中间大部分值仍然保留。

简单说：tail: 去掉中间，只留极端尾部
winsorize:  保留中间，压住极端尾部

2.为什么是这三个参数：lower = -1.1，upper = 1.1，newval = 0？

因为外层已经是：group_zscore(..., industry)

newval = 0 的意思是：中间信号不下注，变成空仓/无信号。这比把中间区域改成别的数更自然，因为我们想降低相关性和噪声暴露，而不是引入新的方向偏置。

不能认为任何表达式外面都能固定套这三个数值。
语法上很多数值型表达式可以套 tail，但 -1.1 / 1.1 只适合已经被 zscore/group_zscore 标准化后的信号
。如果原表达式是 rank 值、原始财务值、收益率、比率、成交量类字段，这两个阈值可能完全不合适。

实践规则：

已 zscore/group_zscore 的信号：可以尝试 ±0.8, ±1.0, ±1.1, ±1.2

rank/ts_rank 信号：通常阈值要按 0~1 区间来设原始字段/比率：先 normalize/zscore 再考虑 tail

这次 1.1 是回测筛出来的折中点：1.0 时 PC 还在 0.7118，1.1 降到 0.6814，再提高到 1.15/1.2 虽然可能继续降 PC，但 margin 已掉到 <0.001，不符合你的硬约束。

3.
group_zscore的数值范围是多少，group_rank的数值范围是多少。在外面套tail,三个参数应该怎么选择？

3.1：group_zscore

group_zscore(x, group) 没有固定上下限。它是在每个 group 内做标准化：

(x - group_mean(x)) / group_std(x)

所以常见值大多在 -3 ~ 3 附近，但理论上可以更大或更小。也因此
tail(..., lower=-1.1, upper=1.1, newval=0) 对 group_zscore 有直观含义：只保留绝对 z-score 大于 1.1 的强信号。

3.2 group_rank

group_rank(x, group) 的数值范围通常是：0 ~ 1
- [code_template] `group_zscore(x,industry), lower=-1.1, upper=1.1, newval=0)`
- [code_template] `group_zscore(x,industry)`
- [code_template] `winsorize(x, std=...)`
- [code_template] `group_zscore(..., industry)`
- [code_template] `group_zscore(x, group)`
- [code_template] `group_mean(x)) / group_std(x)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
