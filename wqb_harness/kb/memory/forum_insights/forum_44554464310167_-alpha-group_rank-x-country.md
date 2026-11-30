---
title: "【alpha模版】group_rank(x , country) - 0.5"
type: forum_insight
permalink: memory/forum_insights/forum_44554464310167_-alpha-group_rank-x-country
item_id: 44554464310167
votes: 0
tags: [forum, low_sharpe, low_sub_universe_sharpe]
---

# 【alpha模版】group_rank(x , country) - 0.5

## Observations
- [summary] 模版

`group_neutralize(
signed_power(
group_rank(ts_arg_min(vec_avg(<向量字段>), <回看窗口>), country) - 0.5,
<幂次>
),
<中性化分组>
)`

这里最关键的部分是：

`group_rank(x, country) - 0.5`

`group_rank(x, country)`
把股票按
`x`
在各自国家内的相对位置转换成 0 到 1 之间的排名。减去
`0.5`
，就是把排名中心从 0.5 移到 0：

排名高于中点：结果为正；

排名低于中点：结果为负；

排名接近中点：结果接近 0。

因此它表达的是
相对所在国家中间水平的偏离方向和幅度
，而不是原始字段的绝对大小。后续的
`signed_power(..., 2)`
保留这个正负方向，并加大远离中点的信号权重。

为什么减去 0.5

不减时，排名通常在 0 到 1 之间，信号全为非负数，高低排名都被表示为正值。
减去
`0.5`
后，排名以中点为零，表达式才能区分排名的两侧，并将中间区域的信号压到接近零。

表达式是由AI帮我生成，后续重新回测时，发现去掉了 -0.5会导致sub-universe sharpe检测项不通过；而添加了 -0.5可以通过sub-universe shape测试。

以下为
`group_rank(x, country) - 0.5：`

以下为没有 - 0.5：
- [code_template] `group_rank(x , country)`
- [code_template] `group_rank(ts_arg_min(vec_avg(<向量字段>), <回看窗口>), country)`
- [code_template] `group_rank(x, country)`
- [code_template] `signed_power(..., 2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
