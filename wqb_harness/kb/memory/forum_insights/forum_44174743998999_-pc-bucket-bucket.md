---
title: "高效降低 PC 的 bucket 模板：bucket 不只是分组，是用不同经济状态来获得 Alpha 的多样性"
type: forum_insight
permalink: memory/forum_insights/forum_44174743998999_-pc-bucket-bucket
item_id: 44174743998999
votes: 0
tags: [forum, general]
---

# 高效降低 PC 的 bucket 模板：bucket 不只是分组，是用不同经济状态来获得 Alpha 的多样性

## Observations
- [summary] 说明

大家好，我是
Jerry

今天分享一套基于 PV1（Price Volume Data for Equity，价格与成交量数据）字段构建的经济状态分桶（Economic State Bucket）模板。

这些模板来自个人研究思路和实际 Alpha 测试经验。

Bucket 本身不是 Alpha，而是一种用于构造 GROUP（分组）的工具。它可以与 WQB 平台中的 group_rank、group_scale、 group_zscore、group_neutralize、 group_normalize、 group_median、 group_mean 等 GROUP 操作符结合，用于发现不同市场状态下的股票行为差异。

本文所有模板均满足：

仅使用 PV1 数据字段；

保留明确经济含义；

覆盖短期、中期、长期市场状态；

适合降低 Alpha 同质化，提高 Alpha 多样性；

适用于 Alpha 研究中的分组、去暴露和横截面比较；

可以直接复制使用。

目录

01｜为什么需要 Bucket 自定义分组

02｜GROUP 字段和 Bucket 分组的区别

03｜为什么经济状态分桶有价值

04｜为什么 Bucket 有助于降低 PC

05｜Bucket 设计原则

06｜超级实用的 Bucket 模板库

07｜如何构建多维经济状态组合

08｜Bucket 分桶数量应该如何设置

09｜全量 Bucket 模板代码汇总

01｜为什么需要 Bucket 自定义分组

在 WQB Alpha 研究中，大多数顾问都会使用 GROUP 类型的字段。 例如：

country（国家）

currency（货币）

exchange（交易所）

market（市场）

sector（行业板块）

industry（行业）

subindustry（子行业）

这些字段非常有价值。 事实上，很多成熟 Alpha 都会使用，例如：

`group_neutralize(alpha, industry)
group_rank(alpha, subindustry)
group_zscore(alpha, sector)`

通过行业、市场等维度进行标准化处理。
但是，随着越来越多顾问使用类似方法，一个新的问题逐渐出现：
大量 Alpha 运用了相似的 GROUP 结构。
尤其是很多顾问会在一二三阶模板体系中使用：

`一阶 Alpha
↓
industry / subindustry 等分组
↓
group 操作符
↓
二阶 Alpha`

这种默认分组方式。
这种方法稳定有效，但也存在一个巨大的问题：

不同顾问产生的 Alpha，虽然原始公式不同，但都拥有相似的横截面结构。

最
- [code_template] `group_neutralize(alpha, industry)`
- [code_template] `group_rank(alpha, subindustry)`
- [code_template] `group_zscore(alpha, sector)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
