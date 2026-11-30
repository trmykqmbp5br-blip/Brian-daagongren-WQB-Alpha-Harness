---
title: "【Alpha灵感】Using cashflow to predict market trends"
type: forum_insight
permalink: memory/forum_insights/forum_31988597274903_-alpha-using-cashflow-to-predi
item_id: 31988597274903
votes: 0
tags: [forum, self_correlation]
---

# 【Alpha灵感】Using cashflow to predict market trends

## Observations
- [summary] 研究报告来源：《Are Cash Flows Better Stock Return Predictors than Profits?》

引文：

我们基于各种运营现金流减去资本支出（cashflow_op - capex）的估计，调整了融资和税务，构建了新的盈利能力指标。与 BGLN（2015）一致，我们在这些比率的分母中使用了总资产（assets）和市值（cap）。我们将这些比率与 Novy-Marx（2013）的毛盈利能力指标、BGLN（2015）的运营盈利能力指标、资产回报率（return on assets）以及基于市值的市盈率倒数（E/P）和相关指标进行了比较。

Alpha 思路：直接实现上述段落中所提内容。

使用的数据：cashflow_op，capex，assets，cap，return_assets

使用的操作符：winsorize，ts_regression，rank，group_rank，bucket

设置：

论文中提到两个使用不同分母的比率：

1）总资产（assets）
2）市值（cap）

我分别进行了处理：

`CBR_MV = (cashflow_op - capex)/cap; alpha = winsorize(ts_regression(rank(CBR_MV),rank(return_assets),4),std=3); signal = group_rank(alpha,bucket(rank(cap),range="0,1,0.1")); signal`

结果：

第二个比率：

`CBR_TA = (cashflow_op - capex)/assets; alpha = winsorize(ts_regression(rank(CBR_TA),rank(return_assets),4),std=3); signal = group_rank(alpha,bucket(rank(cap),range="0,1,0.1")); signal`

结果：

第一个比率显示出明显的信号，但第二个比率没有表现出任何相关性。我是否使用错误？我尝试更换一些数据，并与毛利润（gross profit）进行比较：
- [code_template] `winsorize(ts_regression(rank(CBR_MV),rank(return_assets),4),std=3)`
- [code_template] `group_rank(alpha,bucket(rank(cap),range="0,1,0.1"))`
- [code_template] `winsorize(ts_regression(rank(CBR_TA),rank(return_assets),4),std=3)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
