---
title: "Machine Alpha 基础知识6：模板的拓展——数据处理的重要性，继续以CAPM模型的思路为例"
type: forum_insight
permalink: memory/forum_insights/forum_25526497127959_machine-alpha-6
item_id: 25526497127959
votes: 0
tags: [forum, general]
---

# Machine Alpha 基础知识6：模板的拓展——数据处理的重要性，继续以CAPM模型的思路为例

## Observations
- [summary] 在前一篇系列文章👉
Machine Alpha 基础知识5：模板的拓展——以CAPM模型的思路为例
中，我们介绍了如何以CAPM模型的思路拓展模板。本文今天的讨论重点是将焦点转向 Beta 系数及数据处理（Beta 衡量的是股票相对于其群组的波动性，提供了其相较于同行的相对风险的信息）。

承接本系列前文，Brain 表达中的 CAPM Beta：

`ts_regression ( returns , group_mean ( returns , ts_mean ( cap , 21 ) , 252 , rettype = 2 ) )`

通过将
`rettype`
设置为2，您将得到回归方程的斜率。

实现和扩展： 为了进一步应用这个想法，请在模板框架内进行:

数据准备：与任何数据科学实验一样，干净和准确的数据非常重要。首先进行数据预处理步骤，例如：

`target_data = winsorize ( ts_backfill ( < target_data > , 63 ) , std = 4.0 ) ; market_data = winsorize ( ts_backfill ( < market_data >`
- [code_template] `ts_regression ( returns , group_mean ( returns , ts_mean ( cap , 21 ) , 252 , rettype = 2 ) )`
- [code_template] `winsorize ( ts_backfill ( < target_data > , 63 ) , std = 4.0 )`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
