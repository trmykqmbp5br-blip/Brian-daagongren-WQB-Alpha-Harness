---
title: "收益率的两种写法：ts_returns 与 log_diff 的数学账"
type: forum_insight
permalink: memory/forum_insights/forum_43789908824983_-ts_returns-log_diff
item_id: 43789908824983
votes: 0
tags: [forum, general]
---

# 收益率的两种写法：ts_returns 与 log_diff 的数学账

## Observations
- [summary] 收益率的两种写法：ts_returns 与 log_diff 的数学账

给同一段序列算"变化率"，平台提供了两种口径：
`ts_returns(x, d)`
（相对变化）和
`log_diff(x)`
（对数差分）。多数人只当它们是近似，但背后的数学账值得算清楚。

相对变化：
`ts_returns(x, d) ≈ x[t]/x[t-d] - 1`
。直观、好解释，缺点是
不对称
：涨 50% 再跌 50%，用相对口径看是"回到原点"，算术上却不是。

对数差分：
`log_diff(x) = log(x[t]) - log(x[t-1])`
。它的妙处是
可加性
：把收益连乘变成对数连加，跨期求和、求均值都成了线性运算；同时也天然地把总量的尺度压缩了，极端值的影响减小。

两个口径还有个算术上的区别：相对变化与对数变化在小值时几乎相等（|r| 小 → log(1+r)≈r），差异主要体现在极端值上——而极端值又恰恰是数据里最需要小心的部分。

用法层面，我的建议是：做
序列内比较
（同一家公司自己比），两个口径都可以，但要固定下来别混用；做
横截面分层
时，对数口径的分布通常更温和，而相对口径的信息更"线性"于原始量级。唯一要避免的事，是把两种口径的结果放在同一个式子里面比。
- [code_template] `ts_returns(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
