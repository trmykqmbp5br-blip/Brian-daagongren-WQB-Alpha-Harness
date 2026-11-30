---
title: "【Alpha灵感】在GLB Universe实现基于草木皆兵逻辑构建alpha"
type: forum_insight
permalink: memory/forum_insights/forum_20101484394903_-alpha-glb-universe
item_id: 20101484394903
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】在GLB Universe实现基于草木皆兵逻辑构建alpha

## Observations
- [summary] 文章：

研究报告：方正证券-多因子选股系列研究之八：显著效应、极端收益扭曲决策权重和“草木皆兵”因子-221213

核心idea：

投资要点

显著理论认为那些收益率过分高于市场收益率的股票，会吸引投资者的注意力并引起投资者的过度买入，进而股价会在未来发生回落。我们将这种心理称为“守株待兔”心理，投资者认为这种极端偏离市场的高收益会再次出现，因此纷纷买入这些股票开始等待。

相反，那些收益率过分低于市场收益率的股票，会导致投资者产生恐慌心理并引起投资者的过度卖出，进而股价会在未来发生补涨。我们将这种心理称为“草木皆兵”心理，投资者认为这种极端偏离市场的低收益（或称为严重亏损）会再次出现，因此纷纷卖出这些股票并远离它们。

数据集：使用return简单构建

universe：使用GLB

netrulization：默认subindustry

`mmr = group_mean(returns , 1 , exchange); 用于衡量市场平均收益 exchange为group交易所 ts_delta((mmr - returns) , 60) 60日内的收益情况`

alpha十分优秀 并已经可以直接提交
- [code_template] `group_mean(returns , 1 , exchange)`
- [code_template] `ts_delta((mmr - returns) , 60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
