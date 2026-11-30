---
title: "Machine Alpha 进阶知识6：如何使用PEG比率的思想来创造模板"
type: forum_insight
permalink: memory/forum_insights/forum_32495294399895_machine-alpha-6-peg
item_id: 32495294399895
votes: 0
tags: [forum, general]
---

# Machine Alpha 进阶知识6：如何使用PEG比率的思想来创造模板

## Observations
- [summary] 原文链接：
[Alpha Template] How can you utilize the PEG to create Alphas – WorldQuant BRAIN
欢迎点击并查看更多讨论，或在本贴留言。

今天，让我们深入探讨如何利用市盈增长比率（Price/Earnings to Growth，PEG）来发现 Alpha 思想。PEG 比率是一种股票估值指标，它在传统市盈率（P/E）的基础上加入了公司的盈利增长率。这个指标帮助分析师判断市场是否低估或者高估了股票价格与其盈利增长前景之间的关系。

`📊 基本PEG公式 PEG 比率的基本公式是： PEG = P/E/G 其中： (P/E) = 市盈率 (G) = 预期年度盈利增长率`

🔍
各组成部分解释
市盈率 (P/E)：
这是公司当前股价与每股收益（EPS）的比率。它显示了投资者今天为每赚取一美元盈利愿意支付的价格。

P/E ＝ 当前股票价格 ÷ 每股收益

`预期盈利增长率 (G)： 这是公司盈利预期的年度增长率。你可以通过历史盈利增长率、分析师预测或公司指导进行估算。 G = (E(t+1) - E(t)) / E(t) 其中： (E(t+1)) = 预期下一年的盈利 (E(t)) = 本年度盈利`

🔗
利用PEG寻找Alpha
PEG 比率使你可以在相同基础上比较拥有不同增长率的公司估值情况：

📐
第一种模板
一种常见方法是识别PEG比率低于1的股票，这通常显示该股票相对于其增长潜力可能被低估。相反，PEG比率高于1可能暗示被高估。

例如，你可以使用下面的模板来创建一个捕捉行业内部相对低估或高估情形的 Alpha：

`-group_zscore(P / E / G - 1, industry)`

这个模板计算了基于PEG估值的行业标准化差异。

你可以从现有数据字段中获取 P/E 和 G，或者使用上面的公式自行计算。

或者，你也可以将其构造为：

`<group_compare_op>(<cs_compare_op>(P/E , G), <group>)`

其中：

•
`<cs_compare_op>`
：计算 PEG 比率与市场价格之间差异或比率的操作（例如：减法、除法、向量中性化、回归中性化……）
•
`<group_compare_op>`
：在一个分组内进行比较的操作（例如：group_zscore、group_rank）
•
`<group>`
：分组标准（例如：行业、部门）

✨
关键点
数据灵活性：
变量 (P/E) 和 (G) 可以基于不同的数据源进行估计。你可以使用历史盈利、分析师预估或不同模型来推导预期增长率。或者你可以参考我们之前的帖子，其中讨论了增长率的估算方法！

抽象操作符：
操作符和分组变量是占位符，用来代表最符合你假设的选项。例如，如果你更倾向于使用排名而非z分数进行比较，
`<group_compare_op>`
可能可以采用 group_rank。

模型假设：
请记住，PEG 比率假设增长率保持恒定，因为它只考虑了下一年的增长情况，而这并不一定适用于所有公司。它最适用于盈利增长可预测的公司。

📐
第二种及更多方法
<
- [code_template] `group_zscore(P / E / G - 1, industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
