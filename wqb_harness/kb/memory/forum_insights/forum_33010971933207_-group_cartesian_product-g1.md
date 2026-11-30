---
title: "如何使用group_cartesian_product(g1, g2)这个操作符？"
type: forum_insight
permalink: memory/forum_insights/forum_33010971933207_-group_cartesian_product-g1
item_id: 33010971933207
votes: 0
tags: [forum, general]
---

# 如何使用group_cartesian_product(g1, g2)这个操作符？

## Observations
- [summary] 在 WorldQuant Brain 平台中，group_cartesian_product(g1, g2) 是一个强大的工具，用于将两组因子（或因子组）通过 笛卡尔积（Cartesian Product） 合并成一个新组。这个功能在 多因子组合构建、参数优化、策略合成 等场景中非常有用。

1. 函数核心逻辑

笛卡尔积（Cartesian Product）

定义
：
给定两组
`g1`
和
`g2`
，笛卡尔积会生成所有可能的组合：

text

复制

下载

`g1 × g2 = [(g1[0], g2[0]), (g1[0], g2[1]), ..., (g1[n], g2[m])]`

输出数量
：
`len(g1) * len(g2)`
个组合。

2. 使用示例

案例1：因子组合

假设：

`g1 = ["value", "momentum"]`
（风格因子）

`g2 = ["industry_neutral", "size_neutral"]`
（中性化方法）

调用
`group_cartesian_product(g1, g2)`
后：

`combinations = group_cartesian_product(g1, g2)`

3. 实战应用场景

（1）多因子模型构建

目标
：合成多个因子（如
`quality + momentum + low_vol`
）。

步骤
：

用
`group_cartesian_product`
生成所有可能的双因子组合。

计算每个组合的IC，筛选出高IC组合。

进一步合成三因子（如
`(quality + momentum) + low_vol`
）。

（2）中性化策略优化

目标
：找到最佳中性化方式（如
`industry`
vs
`industry + size`
）。

方法
：

python

复制

下载
- [code_template] `group_cartesian_product(g1, g2)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
