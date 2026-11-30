---
title: "被大部分顾问忽略了的基本设置 - NanHandling到底设置成ON还是OFF"
type: forum_insight
permalink: memory/forum_insights/forum_43562519639063_---nanhandling
item_id: 43562519639063
votes: 0
tags: [forum, general]
---

# 被大部分顾问忽略了的基本设置 - NanHandling到底设置成ON还是OFF

## Observations
- [summary] 我们都知道回测时有Nan Handling、Pasteurize这些设置，但包括我在内的很多顾问，对这些设置的理解很长时间都停留在纸面阶段，甚至认为无关紧要。直到最近做了些详细的研究，发现并不是这样。今天先来说说Nan Handling。

官方文档
中的解释笼统地提到，Nan Handling对ts系列运算符和group系列运算符的处理逻辑：

但经过反复测试验证，发现和具体操作符（以及数据字段）的选择关系很大。先简单说下结论，就是只有在遇到ts_sum、group_median，并且是稀疏数据字段的情况下，设置为ON和OFF回测表现差异巨大：

稀疏数据字段

我们看看极稀疏字段
`anl4_fs_guidances_basic_qf_nd_eps_value`
（股票覆盖率29%，时间覆盖率未知）。为直观起见，这里中性化暂时设成None。

设置

参与选股的股票数

OFF

947（只有真有数据的）

ON

3129（全市场都进来了）

可以看到，Nan Handling设置成ON时，股票覆盖率大幅增加，NaN 被填成 0，几乎全市场 3129 只股票都进来了。这就和设置成OFF的最根本的差别，造成回测表现明显不同。

而如果换成est_eps这类覆盖度较高的字段，设置为ON和OFF的表现就差别很小 。

时间序列操作符：只有
`ts_sum`
能看出差别，
`ts_mean`
/
`ts_zscore`
等几乎无感

上面的例子同时也说明了ts_sum对Nan Handling非常敏感。官网的例子是
`ts_zscore(etz_eps, 252)`
举例，说 ON 会"全 NaN 返回 0"。但我实测发现这个例子并不典型，哪怕是这样anl4_fs_guidances_basic_qf_nd_eps_value的稀疏字段，ON和OFF对ts_zscore也几乎没影响。
- [code_template] `ts_zscore(etz_eps, 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
