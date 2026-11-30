---
title: "【Alpha灵感】PB-ROE框架实践"
type: forum_insight
permalink: memory/forum_insights/forum_19377705303063_-alpha-pb-roe
item_id: 19377705303063
votes: 0
tags: [forum, low_sharpe]
---

# 【Alpha灵感】PB-ROE框架实践

## Observations
- [summary] 灵感来源：

公众号
https://mp.weixin.qq.com/s/iGGAeDvlf8H6Xq8YzSlEvg
，两个简单的GARP因子，帮这位量化基金经理，跻身同类Top10。

国泰君安，2011.09，《基于全市场的GARP选股研究》

国信证券，2012.06，《基于GARP的价值投资选股策略》

国信证券，2012.08，《基于GARP的Alpha选股指数增强策略》

概述：PB-ROE框架来源于经典的投资策略思想GARP策略，即为“Growth at a Reasonable Price”，基于此，我们对该思路进行复现加工。PB-ROE框架思想是在估值中枢（以PB，即price-to-book ratio衡量）相对稳定的行业内筛选具有一定成长性（以ROE的增长率衡量）的股票进行投资。整体偏向小盘股，尽量避免周期股。

实现：

主要用到的数据有两个，分别是PB，用Brain平台的fnd17_price2bk; 另一个是ROE, 使用平台的return_equity。

在使用PB-ROE框架时核心思想是对PB进行从小到大排列，ROE进行从大到小排列，但是他们的组合方式有多种模式。分别是两种排序分别进行然后对rank进行加权求和，另一类是先按其中一个排序进行筛选，筛选后的股票再按另一个指标排序。下边分别对两类思路进行测试验证。

对于ROE增速的使用参考文章中的多阶段加权方法，对于PB直接使用。

分别排序并对rank加权

0.1 * group_rank(if_else(fnd17_price2bk < 0, 0, -fnd17_price2bk), densify(industry)) + 0.9 * group_rank(if_else(fnd17_price2bk < 0, 0, roe_acc), densify(industry))

可以看到整体PnL是有盈利的趋势，但是Sharpe过低。

先对PB排序再对ROE排序

pb_remove_neg = if_else(fnd17_price2bk < 0, nan, fnd17_price2bk);

pb_rank = group_rank(-pb_remove_neg, densify(subindustry));

roe_rank = group_rank(if_else(pb_rank < 0.8, nan, roe_acc), densify(subindustry));

if_else(roe_rank < 0.95, nan, roe_rank)
- [code_template] `group_rank(if_else(fnd17_price2bk < 0, 0, -fnd17_price2bk), densify(industry)) + 0.9 * group_rank(if_else(fnd17_price2bk < 0, 0, roe_acc)`
- [code_template] `if_else(fnd17_price2bk < 0, nan, fnd17_price2bk)`
- [code_template] `group_rank(-pb_remove_neg, densify(subindustry))`
- [code_template] `group_rank(if_else(pb_rank < 0.8, nan, roe_acc), densify(subindustry))`
- [code_template] `if_else(roe_rank < 0.95, nan, roe_rank)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
