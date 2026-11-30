---
title: "【Alpha Idea｜ATOM】ASI EBIT 单字段：刚到高位，和在高位待了半年，应该同分吗？"
type: forum_insight
permalink: memory/forum_insights/forum_43839032592919_-alpha-idea-atom-asi-ebit
item_id: 43839032592919
votes: 0
tags: [forum, low_margin]
---

# 【Alpha Idea｜ATOM】ASI EBIT 单字段：刚到高位，和在高位待了半年，应该同分吗？

## Observations
- [summary] 这次分享一条 ASI 的 ATOM 单字段 Alpha。

我没有先找第二个字段做组合，而是先从 EBIT 这个字段本身出发，想清楚一个比较具体的问题：

两家公司的 EBIT 当前都处在自身历史高位，一家是刚刚升上来，另一家已经在高位维持了一段时间，它们应该拿到相同的分数吗？

我这次给出的答案是：不完全一样。

先用时序排名判断 EBIT 当前处于自身历史什么位置，再用一段线性衰减观察这种高排名有没有持续下来。相比只看最新一期数值，这条结构更偏向“持续处于自身历史高位”的公司。

本次表达式：

`ts_decay_linear(
ts_rank(ebit, 252),
120
)`

字段
`ebit`
来自 Fundamental Point in Time Data，页面定义为
Normalized Earnings before Interest and Taxes
，也就是标准化的息税前利润，类型为 Matrix。它不是 EBIT Margin，也不是 EBIT 增长率。

当前 IS 结果：

一、为什么不直接对 EBIT 做横截面排名？

最简单的版本当然可以写成：

`rank(ebit)`

但这样首先比较的是不同公司的 EBIT 数值。

在 ASI 里，公司规模、币种、行业结构和会计口径都可能不同。绝对 EBIT 较高，很多时候首先说明公司体量较大，不一定说明它当前的经营状态相对过去更突出。

所以我先换了一个问题：

不比较公司之间谁的 EBIT 更大，只看每家公司当前 EBIT 在自己的历史中处于什么位置。

对应的处理是：

`ts_rank(ebit, 252)`

这里用过去252日作为参照。

如果当前 EBIT 接近这只股票过去252日里的高位，时序排名就会比较高；如果接近历史低位，排名就会比较低。

因此，它关注的不是绝对利润，而是
当前 EBIT 相对自身历史的位置

举一个简化例子：

公司甲当前 EBIT 为1000，但过去经常达到1200；

公司乙当前 EBIT 为100，但过去大多只有60到80。

虽然甲的绝对 EBIT 更高，但乙当前相对自己的历史可能更突出。

这就是我先做时序排名，而不是直接做横截面排名的原因。

二、252日里可能只有少数几个真正不同的财报值

这里也不能把252日理解成252份独立的财务报告。

EBIT属于基本面字段，通常不会每天产生一份新的经营结果。很多交易日里，平台使用的可能仍然是最近一次已知值。

所以，
`ts_rank(ebit,252)`
更准确的理解是：

把当前可用的 EBIT 状态，放进过去252个日频观测中比较。

窗口中可能存在大量重复值。

这会带来两个影响。

第一，新财报更新后，排名可能突然变化。

第二，即使 EBIT 没有再次更新，随着旧观测移出窗口，当前值在窗口里的相对位置仍可能发生变化。

也就是说，Alpha 每天变化，不一定代表公司每天都有新的经营信息，其中一部分变化来自滚动窗口本身。

数据集页面标注为 Point in Time，并说明包含原始值和重述值，用于历史研究时仍需要确认当前字段使用的具体版本与可用日期。 image(20260929-083545)

三、只看今天的排名，还区分不
- [code_template] `ts_rank(ebit, 252)`
- [code_template] `rank(ebit)`
- [code_template] `ts_rank(ebit,252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_MARGIN]]
