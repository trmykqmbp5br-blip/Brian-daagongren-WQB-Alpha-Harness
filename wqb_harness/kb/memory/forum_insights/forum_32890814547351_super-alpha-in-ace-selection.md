---
title: "Super Alpha in ACE Selection策略分享"
type: forum_insight
permalink: memory/forum_insights/forum_32890814547351_super-alpha-in-ace-selection
item_id: 32890814547351
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, self_correlation]
---

# Super Alpha in ACE Selection策略分享

## Observations
- [summary] 1. 高质量低相关性策略

Selection Handling = "Positive", Selection Limit = 300

in(competitions, "ACE2023") * (1 - prod_correlation) * (1 - self_correlation) * (author_sharpe >= 2)

说明: 选择ACE竞赛中产品相关性和自相关性较低、夏普比率较高的Alpha

2. 平衡型组合策略

Selection Handling = "Positive", Selection Limit = 250

in(competitions, "ACE2023") * if_else(category == "PRICE_MOMENTUM", 2, if_else(category == "PRICE_REVERSION", 1.5, if_else(category == "FUNDAMENTAL", 3, 1))) * (turnover < 0.3) * (author_fitness < 2)

说明: 基本面策略权重最高，动量次之，回归第三，控制换手率和适应度

3. 多样化数据源策略

Selection Handling = "Non-Zero", Selection Limit = 200

in(competitions, "ACE2023") * dataset_count * datacategory_count * (operator_count < 50) * (author_prod_correlation < 0.4)

说明: 偏好使用多数据源、多数据类别但操作符相对简单的Alpha

大家好，我是G4组的成员，本周我的权限是ACE。通过最近的一些Selection，我成功交出了2个ACE的SA，corr大约在0.4左右。这些SA的优化，主要是通过调教AI的方式得到的，过程虽然不容易，但效果还是蛮不错的。赛后我计划将这个方法分享给大家，届时会有更多细节可以参考。
- [code_template] `if_else(category == "PRICE_MOMENTUM", 2, if_else(category == "PRICE_REVERSION", 1.5, if_else(category == "FUNDAMENTAL", 3, 1))) * (turnover < 0.3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
