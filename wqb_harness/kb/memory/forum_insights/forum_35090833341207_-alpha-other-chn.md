---
title: "【Alpha灵感】Other数据字段关系分析、因子组成并在CHN中进行实证"
type: forum_insight
permalink: memory/forum_insights/forum_35090833341207_-alpha-other-chn
item_id: 35090833341207
votes: 0
tags: [forum, concentrated_weight]
---

# 【Alpha灵感】Other数据字段关系分析、因子组成并在CHN中进行实证

## Observations
- [summary] 众所周知，以Other开头的数据集非常之多，广泛分布在各个数据之中。

不同Other数据集，数据结构可能完全不同，难以用统一的方案提取Alpha。

为简单起见，此处以CHN中的other561为例进行描述，并用other496、other551举例：

一、 数据特征（借助Kimi大模型）

1. 字段命名规则：oth561_[grouping]_[action]_[entity]_[metric]
grouping： 分组方式（basic_stat, user_experience_division, ...）
action：      行为类型（buy, sell, net_buy, net_sell, total）
entity：       实体类型（user, portfolio, rebalancing）
metric：      指标类型（num, value, share, weight, price_avg, price_median）

2.字段关系分类：
行为对称型：买入 vs 卖出，比如buy_user_num vs sell_user_num
行为推导型：净买入 = 买入 - 卖出，比如net_buy_user_num ≈ buy_user_num - sell_user_num
实体层级型：用户 → 投资组合 → 调仓，比如buy_user_num → buy_portfolio_num → buy_rebalancing_num
指标衍生型：数量 → 价值 → 权重，比如buy_rebalancing_share → buy_rebalancing_value → buy_rebalancing_weight
分组对比型：不同分组维度下的同一指标，比如buy_user_num（经验 vs 行业 vs 调仓频率 vs 股票分散度）
价格分布型：平均 vs 中位数，比如buy_rebalancing_price_avg vs buy_rebalancing_price_median
生命周期型：首次行为 vs 总行为，比如，first_buy_user_num vs buy_user_num

二、应用举例（结合genius考核方向，聚焦少操作符、简单表达式、多样性泛化）
1. 情绪一致性（分组对比型）：用“行业用户行为一致性”作为情绪指标：
当所有人都买入时，可能见顶；当还有人没动手时，可能还没涨完。

oth561_basic_stat_buy_user_num
== vec_avg(oth561_user_industry_division_total_active_user_num)

2. 捕捉成本错位（价格分布型）：用“市场操作热度”当参照，过滤掉那些“看起来忙，其实没钱进来”的行业；表达式为真时，短期偏空，等待资金回流再做多。

oth561_basic_stat_net_buy_portfolio_num < vec_avg
- [code_template] `vec_avg(oth561_user_industry_division_total_active_user_num)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
