---
title: "【Alpha Idea】预期股息率的“相对偏离”：JPN 市场里的收益预期标准化尝试"
type: forum_insight
permalink: memory/forum_insights/forum_43576793820055_-alpha-idea-jpn
item_id: 43576793820055
votes: 0
tags: [forum, general]
---

# 【Alpha Idea】预期股息率的“相对偏离”：JPN 市场里的收益预期标准化尝试

## Observations
- [summary] 研究范围：JPN / TOP1600 / Delay 1。本文分享一条已提交 Alpha 的研究思路、数据处理和实现路径，不构成投资建议。

1. 核心 Idea

这次的起点是一个比较常见、但容易被简单化的观察：高预期股息率通常会被理解为“便宜”或“有收益缓冲”，但单看绝对股息率，容易把不同类型的股票混在一起。

例如，同样是 4% 的预期股息率，在成熟行业、周期行业和高波动行业里的含义并不相同；同时，股息率上升也可能不是分红预期改善，而是股价下跌造成的被动抬升。因此，我没有直接把预期股息率作为排序信号，而是把问题拆成两层：

1. 当前预期股息率相对于该股票自身历史处在什么位置； 2. 这个位置相对于日本市场中相似股票的同组分布是否仍然突出。

如果一只股票的未来 12 个月预期股息率明显高于自身历史水平，同时在相对同质的股票分组中也处于较高位置，它可能同时具备两种特征：

市场对未来现金回报的预期正在改善；

当前价格尚未完全反映这种收益预期，或者市场给予了更高的收益率补偿。

当然，这个逻辑并不等于“股息率越高越好”。高股息也可能来自价格快速下跌、盈利恶化或未来分红不可持续，所以本 Alpha 更关注“相对偏离”，而不是绝对数值。

2. 数据处理

本次主要使用
`analyst48`
Dataset 中的字段：

`anl48_bp12m_yld`
：未来 12 个月的预期股息率，类型为 VECTOR。

这个字段的关键难点是它不是单一的股票-日期数值，而是同一股票在同一日期可能对应多条预测记录。因此，第一步先将 VECTOR 聚合为股票-日期层面的平均值：

`avg_yield = vec_avg(anl48_bp12m_yld)`

这样做的目的不是追求更复杂的预测组合，而是避免某一条单独记录直接决定当天信号，同时保留多条预测对整体预期的共同信息。

随后，对平均预期股息率做 240 日时间序列标准化：

`time_relative_yield = ts_zscore(avg_yield, 240)`

这里得到的不是“谁的绝对股息率最高”，而是“当前股息率相对于自身过去 240 个交易日的偏离程度”。这样可以减少不同股票长期收益率水平不同带来的横向不可比问题。

最后，使用日本市场的分组键
`sta1_alljpn_513_c50`
做组内标准化：

`group_relative_yield =
group_zscore(time_relative_yield, sta1_alljpn_513_c50)`

这一层主要是为了让信号在相对同质的股票群体中进行比较，减少不同股票群体之间的尺度差异。

提交时平台设置了
`nanHandling=ON`
、
`pasteurization=ON`
和
`unitHandling=VERIFY`
。这些设置分别用于处理缺失值、限制异常值影响并检查字段单位兼容性。

3. 实现方式

核心逻辑可以概括为：

`vector_field
-> average across observations
-> 240-day time-series z-score
-> group-wise cross-sectional z-score`

对应的 FastExpr 表达式为：

`group_zscore(
ts_zscore(
vec_avg(anl48_bp12m_yld),
240
),
sta1_alljpn_513_c50
)`

各个关键 Operator 的作用如下：

`vec_avg`
：把预测记录层面的 VECTOR 字段折叠为股票-日期层面的平均预期；
- [code_template] `vec_avg(anl48_bp12m_yld)`
- [code_template] `ts_zscore(avg_yield, 240)`
- [code_template] `group_zscore(time_relative_yield, sta1_alljpn_513_c50)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
