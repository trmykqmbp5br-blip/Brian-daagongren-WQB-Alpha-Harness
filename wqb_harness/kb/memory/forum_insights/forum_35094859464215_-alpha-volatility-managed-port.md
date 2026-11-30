---
title: "【Alpha灵感】Volatility Managed Portfolios"
type: forum_insight
permalink: memory/forum_insights/forum_35094859464215_-alpha-volatility-managed-port
item_id: 35094859464215
votes: 0
tags: [forum, low_sharpe]
---

# 【Alpha灵感】Volatility Managed Portfolios

## Observations
- [summary] Paper:
Volatility Managed Portfolios

Link:
https://www.nber.org/papers/w22208

这篇论文《Volatility Managed Portfolios》（Moreira & Muir, 2016）提出了一个核心思想：

当市场波动率高时降低风险敞口，波动率低时增加风险敞口，可以显著提高投资组合的Sharpe比率，并获得显著的正Alpha。

传统的投资理论认为，
高波动率时期应当伴随更高的预期收益
，即风险与回报成正比。然而，作者发现：

实际中，
波动率虽然可预测
，但
并不能有效预测未来收益
；

因此，在高波动时期减少风险暴露，在低波动时期增加暴露，可以
优化风险收益权衡
；

这种策略被称为
“波动率管理”
（volatility timing）。

作者对以下因子进行了测试：

市场因子（Market）

Fama-French 三因子和五因子模型（SMB、HML、RMW、CMA）

动量因子（Momentum）

投资因子和盈利因子（IA、ROE）

外汇套利因子（FX Carry）

Alpha（超额收益）显著提升。

核心思路

我们将论文中的“波动率管理”思想转化为
WorldQuant 的 Alpha 表达式
，即：

Alpha = 因子信号 / 波动率

其中：

因子信号
：可以是任何基本面或价格因子（如 ROE、动量、估值等）；

波动率
：使用过去一段时间（如 20 日）收益率的标准差。

`Alpha = ts_zscore(bookvalue_ps / close / ts_std_dev(ts_delta(close, 1), 20), 5);`

bookvalue_ps / close
：账面市值比（P/B 的倒数）；
同样除以波动率，
低波动时更看重估值

根据以下的配置进行回测：

结果并不满足提交标准。

对alpha公式进行改进：

增加两条基本面数据：

`ep = eps / close
cp = cashflow_op`
- [code_template] `ts_zscore(bookvalue_ps / close / ts_std_dev(ts_delta(close, 1), 20), 5)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
