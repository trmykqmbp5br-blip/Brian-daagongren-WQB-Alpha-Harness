---
title: "Machine Alpha 进阶知识3：如何使用分析师数据中的期限结构"
type: forum_insight
permalink: memory/forum_insights/forum_32092606398999_machine-alpha-3
item_id: 32092606398999
votes: 0
tags: [forum, general]
---

# Machine Alpha 进阶知识3：如何使用分析师数据中的期限结构

## Observations
- [summary] 原文链接：
[Alpha Template] How do you utilize different periods of estimation – WorldQuant BRAIN
欢迎点击并查看更多讨论，或在本贴留言。

今天，我们将深入探讨如何利用常见分析师数据集中的期限结构来挖掘潜在的 Alpha 信号。当你查看诸如
`analyst14`
和
`analyst15`
之类的数据集时，会发现它们在多个字段中展现了期限结构。例如，当你研究
`anl14_mean_eps`
时，会发现多个字段共享相同的前缀，但在时间范围上有所不同，比如
`fp1`
、
`fp2`
、
`fy1`
、
`fy2`
等。

🔍
理解时间范围：

fp1
：表示即将到来的季度。

fy1
：表示即将到来的年度。

这些不同的后缀表示各自的时间范围，使你能够推导出多个时期的预估增长差异。

📊
示例模板：
一个潜在的模板可以是：

`group_zscore(subtract(group_zscore(anl14_mean_eps_<period1>, industry), group_zscore(anl14_mean_eps_<period2>, industry)), industry)`

此模板捕捉了第一时期和第二时期的平均估算值之间的行业标准化差异。基于之前的模板，你可以进一步扩展：

`<group_compare_op_1>(<diff_op>(<group_compare_op_2>(anl14_mean_eps_<period1>, <group_2>), <group_compare_op_3>(anl14_mean_eps_<period2>, <group_3>)), <group_1>)`

✨
关键点：

保持前缀一致
：
`anl14_mean_eps_`
的前缀被保留，以确保比较在可比指标之间进行，避免 Alpha 搜索陷入随机比较。

抽象化选择
：所有操作符和分组数据都成为抽象化的选择，每一个都体现了原始选择背后的经济直觉。例如，
`<group_compare_op_1>`
最初可能使用
`group_zscore`
，但其他有效选项还包括
`group_rank`
，它也可以将工具与其在
`<group_1>`
中的同行进行比较。

📂
更多数据集信息：
数据集还包括其他有价值的信息，例如估算数量、估算的标准差等。
- [code_template] `group_zscore(subtract(group_zscore(anl14_mean_eps_<period1>, industry), group_zscore(anl14_mean_eps_<period2>, industry)), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
