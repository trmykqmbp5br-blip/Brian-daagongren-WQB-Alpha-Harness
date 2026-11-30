---
title: "ts_theilsen 操作符理解与应用"
type: forum_insight
permalink: memory/forum_insights/forum_35220198616983_ts_theilsen
item_id: 35220198616983
votes: 0
tags: [forum, general]
---

# ts_theilsen 操作符理解与应用

## Observations
- [summary] ts_theilsen(x,y,n) 操作符按照学习文档上的解释过去n天输入的 Theil Sen 斜率估计，该估计
是通过选择通过成对点的所有线的斜率的中值来稳健地将线拟合到平面中的采样点。具体而言是计算所有样本点中两两配对的斜率，然后将斜率从小打到排列，取中位数作为最终的斜率估计，该方法可以看做简单线性回归的一种近似替代。相比于简单线性回归，该估计对于测量误差和离群数据没有那么敏感，是一种相对稳健的非参数估计。
- [code_template] `ts_theilsen(x,y,n)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
