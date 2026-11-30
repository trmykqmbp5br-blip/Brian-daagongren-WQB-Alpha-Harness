---
title: "【SuperAlpha灵感】在combo中实践低波思想"
type: forum_insight
permalink: memory/forum_insights/forum_33503946611095_-superalpha-combo
item_id: 33503946611095
votes: 0
tags: [forum, general]
---

# 【SuperAlpha灵感】在combo中实践低波思想

## Observations
- [summary] 如题

基于低波思想写出的combo，根据最近一年的收益波动率倒数进行加权从而构建组合。

stat=generate_stats(alpha);

1/ts_std_dev(stat.returns,252)

这个combo在不同select下都能较为明显地抑制波动，以下给出一个例子：

原始组合（1）

低波combo下的组合

在not own上的表现：
- [code_template] `ts_std_dev(stat.returns,252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
