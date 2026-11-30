---
title: "【内容不符直通不通过】【Alpha灵感】从经典Alpha因子开始到在高债务股中发现机会"
type: forum_insight
permalink: memory/forum_insights/forum_34584605492887_-alpha-alpha
item_id: 34584605492887
votes: 0
tags: [forum, general]
---

# 【内容不符直通不通过】【Alpha灵感】从经典Alpha因子开始到在高债务股中发现机会

## Observations
- [summary] 在WORLDQUANT的教程中看到alpha因子：rank(-returns)

这个因子基于“均值回复”的假设，认为涨的股票后面更可能跌，而跌的股票更可以回调。

它的PnL曲线是这样的：

但单纯“均值回复”的假设过于简单粗暴，并非所有的股票都是“涨的股票后面更可能跌，而跌的股票更可以回调”。

那我们就进一步提问：什么样的股票在跌了之后才更容易涨回来？

基于上面的提问，我们进一步假设：优质的股票下跌可能是因为暂时的市场情绪或短期的问题所导致，其内在价值会为它实现“回调”提供动力。

现在问题转化为：如何提取股票的质量因子，从而过滤出优质股票？

现在对股票质量因子建模，先找到可能的影响因素：

低负债

稳定现金流

高盈利能力

这里只验证低负债这个因素，其他的后面再更多的探索。

构建新的Alpha： rank(-returns)*(-rank(debt))
- [code_template] `rank(-returns)`
- [code_template] `rank(-returns)*(-rank(debt))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
