---
title: "【Alpha灵感】“101 Formulaic Alphas”中alpha#17模板的复现"
type: forum_insight
permalink: memory/forum_insights/forum_34313796928023_-alpha-101-formulaic-alphas
item_id: 34313796928023
votes: 0
tags: [forum, high_turnover]
---

# 【Alpha灵感】“101 Formulaic Alphas”中alpha#17模板的复现

## Observations
- [summary] 标题：101 Formulaic Alphas

作者：Zura Kakushadze§†1

概述：在论文中作者提供了101个alpha以供读者测试和复现，其中的一个基于价格反转，价格加速度以及成交量相确认的公式
Alpha#17
,旨在捕捉短期内由于价格动量衰竭和交易活动异常导致的反转机会；本文旨在基于这个公式的思路下尝试复现并验证这个思路。

Alpha idea:

直接放上论文中的
Alpha#17
和回测结果：

(-1 * rank(ts_rank(close, 10))) * rank(delta(delta(close, 1), 1)) * rank(ts_rank((volume / adv20), 5))

换手率高是可以预见的，接下来我将一步步进行分析和改进：

第一步

价格位置控制方向，这是一个反转信号；使用了ts_rank操作符，窗口期是十日，可以看出作者想捕捉收盘价相对于自身历史10天的位置，没有平滑信号可能是想要灵敏的捕捉价格位置。如果价格处于中位，微小波动可能导致频繁调仓。

改进方法：

ts_mean平滑型号，窗口期选择两天，不想过度的平滑导致信号延迟；使用group_rank消除子行业影响

PL10 = -1 * group_rank(ts_rank(ts_mean(close, 2), 10), subindustry)
- [code_template] `rank(ts_rank(close, 10))) * rank(delta(delta(close, 1), 1)) * rank(ts_rank((volume / adv20), 5))`
- [code_template] `group_rank(ts_rank(ts_mean(close, 2), 10), subindustry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
