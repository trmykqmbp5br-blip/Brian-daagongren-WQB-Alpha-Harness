---
title: "极值处理全家桶：winsorize、truncate、clamp 与 nan_out"
type: forum_insight
permalink: memory/forum_insights/forum_43789954485527_-winsorize-truncate-clamp
item_id: 43789954485527
votes: 0
tags: [forum, general]
---

# 极值处理全家桶：winsorize、truncate、clamp 与 nan_out

## Observations
- [summary] 极值处理全家桶：winsorize、truncate、clamp 与 nan_out

数据里总有那么几个"天文数字"。处理它们，平台给了一整套工具，关键在于分清每种工具的"裁法"：

`winsorize(x, std=4)`
：以均值为中心，把超出 N 个标准差的值
压回边界
。描述里给了校准：std=2/3/4/5 大约裁掉 4.5%/0.27%/0.01%/0.0001% 的极端值。这是最常用的位置。

`truncate(x, maxPercent=0.01)`
：直接按百分位截断——把超过给定分位比例的值封顶，属于"分位裁剪"思路，对分布形状的假设最少。

`clamp(x, lower, upper)`
：限幅，把值钳到 [lower, upper] 区间；它的反向模式
`inverse=true`
可以把区间内的值替换成 mask（比如"只保留中间段之外的值"）。

`nan_out(x, lower, upper)`
：越界就
置为缺失
而不是截断。区别很重要：截断保留"大小"信息，置空则让数据天然地把权重让给其它标的。

还有一个总被忽略的：
`pasteurize(x)`
——把 INF 和不在股票池内的标的置空。它更像"卫生检查"而非"裁剪"，建议放在几乎所有管道的最前面。

工程上的顺序感：先
`pasteurize`
清理非有限值，再决定用分位截断还是标准差截断，最后再进标准化（rank/zscore）。顺序反了，极值会污染标准化的分母。
- [code_template] `winsorize(x, std=4)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
