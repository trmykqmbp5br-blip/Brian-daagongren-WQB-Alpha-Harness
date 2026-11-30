---
title: "缺失值决定 composite 上限：填 NaN 前的三步拆解"
type: forum_insight
permalink: memory/forum_insights/forum_43751849641367_-composite-nan
item_id: 43751849641367
votes: 0
tags: [forum, low_sharpe]
---

# 缺失值决定 composite 上限：填 NaN 前的三步拆解

## Observations
- [summary] 多字段 composite 的上限往往不是信号质量，而是缺失值。一个字段只覆盖一半 universe，你直接 rank(A) + rank(B)，缺失那一半同时变 NaN，组合只交易重叠子集，等于白跌一半持仓还怪 Sharpe 不够。数据上常用且容易踩的坑有四个：
1) 覆盖率：先在 list 端确认每条腿的有效覆盖，缺得多就先做填充再相加，别让 NaN. 互相传播。
2) 归一化选择：月更字段日度几乎不变，此时 rank 比 zscore 稳，zscore 会把少数真实移动放大成离群值。
3) 中位补齐：把每条腿组内拉平后，对缺失持仓用该组中位信号补 0，比 drop 缺失所在的制作保留大多数名字。
4) 正向空窗填充：用 group_backfill / ts_backfill 把空的观测往前延展，再把各腿正交残差化，组合增量更纯粹。
最朴素的检验永远是：合 后持仓能不能覆盖了更好那条腿覆盖的名单。
- [code_template] `rank(A) + rank(B)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
