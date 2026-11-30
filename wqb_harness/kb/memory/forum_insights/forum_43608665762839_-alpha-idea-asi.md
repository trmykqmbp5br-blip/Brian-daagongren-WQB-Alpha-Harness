---
title: "【Alpha Idea】共同权益占总资产稳定性在亚洲(ASI)低波动市场的因子化尝试"
type: forum_insight
permalink: memory/forum_insights/forum_43608665762839_-alpha-idea-asi
item_id: 43608665762839
votes: 0
tags: [forum, general]
---

# 【Alpha Idea】共同权益占总资产稳定性在亚洲(ASI)低波动市场的因子化尝试

## Observations
- [summary] ASI因为加了很多的测试条件导致做出RA的难度增大，但是据说ASI的因子对于增加COMBINED有明显的正向作用。因此这个赛级又开始做ASI 因子了，现在分享代表性的一个ASI Fundamental的因子。

1. 核心 Idea

这个 Alpha 的出发点是一个比较朴素的财务稳定性假设：在亚洲市场的低波动股票池里，公司的资本结构如果更加稳定，往往意味着经营质量、资产负债结构和融资状态没有发生剧烈变化。这里没有直接使用“共同权益占总资产”这个水平值，而是关注它在一段时间内的波动程度。

直觉上，Common Equity / Total Assets 可以近似反映公司资产中由普通股权益支撑的比例。如果这个比例在短期内波动很大，可能意味着资产结构、权益结构或会计口径出现较大扰动；反过来，波动较低的公司可能更接近“稳态经营”。在 MINVOL1M 这种低波动 universe 中，这类财务稳定性信号可能更容易转化为防御型超额收益。

因此，本 idea 尝试做的是：
偏好共同权益占总资产比例更稳定的股票，降低对财务结构近期剧烈波动公司的暴露。

2. 数据处理

使用的数据集为：

- Dataset：other466，Aggregated Fundamental Data
- 字段：oth466_rt_com_eq_assets_q
- 含义：Common Equity % Total Assets
- 类型：Matrix
- 区域：ASI
- Delay：1
- Universe：MINVOL1M
- Coverage：1.0

数据处理上主要做了三步：

第一，对季度基本面比例字段做时间序列波动度提取，使用 42 日窗口计算：

x = ts_std_dev(oth466_rt_com_eq_assets_q, 42)

第二，对波动度取反：

reverse(x)

这里的含义是：
波动越低，信号越高。也就是把“财务结构稳定性”转成正向 alpha signal

第三，在交易前加入 country 层面的 rank 过滤，只保留相对更稳定的一部分股票，避免极端不稳定样本进入组合：

less(group_rank(reverse(x), country), 0.8)

最后再在 sector 内做 scale，使行业内权重更均衡，减少单一行业暴露。

3. 实现方式

核心表达式逻辑如下：

`x = ts_std_dev(oth466_rt_com_eq_assets_q, 42); trade_when( less(group_rank(reverse(x), country), 0.8), group_scale(reverse(x), sector), -1 )`

关键 operator：

- ts_std_dev(x, 42)：衡量字段在 42 日窗口内的稳定性。
- reverse(x)：将“高波动”反转为“低波动更优”。
- group_rank(..., country)：在国家维度内排序，减少亚洲多市场之间的结构差异。
- less(..., 0.8)：过滤掉 country 内稳定性排名较差的一部分股票。
- group_scale(..., sector)：在 sector 内缩放信号，降低行业集中。
- trade_when(condition, alpha, -1)：只有满足稳定性条件时交易，否则退出持仓。

Setting 选择：

- Region：ASI
- Universe：
- [code_template] `ts_std_dev(oth466_rt_com_eq_assets_q, 42)`
- [code_template] `group_rank(reverse(x), country), 0.8)`
- [code_template] `trade_when( less(group_rank(reverse(x), country), 0.8), group_scale(reverse(x), sector), -1 )`
- [code_template] `ts_std_dev(x, 42)`
- [code_template] `group_rank(..., country)`
- [code_template] `group_scale(..., sector)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
