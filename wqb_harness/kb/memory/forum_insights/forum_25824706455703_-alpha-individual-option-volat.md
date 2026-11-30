---
title: "【Alpha灵感】Individual Option Volatility Smirk"
type: forum_insight
permalink: memory/forum_insights/forum_25824706455703_-alpha-individual-option-volat
item_id: 25824706455703
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# 【Alpha灵感】Individual Option Volatility Smirk

## Observations
- [summary] 论文题目：What Does Individual Option Volatility Smirk Tell Us about Future Equity Returns?

Alpha 核心思路

这篇论文研究了波动率微笑（volatility smirk）的预测能力,即远价看跌期权和平价看涨期权的隐含波动率之差,对未来股票收益的影响。作者发现,在其交易期权中具有最陡峭波动率微笑的股票,相比具有最不明显波动率微笑的股票,风险调整后的年化收益率低约10.9%。这种可预测性至少持续6个月,且具有最陡峭波动率微笑的公司在下一季度经历最严重的盈利冲击。结果表明,波动率微笑中包含的信息与公司基本面有关,而股票市场在吸收这些信息方面反应缓慢。

原文中公式为：

Alpha setting

文中样本数据来自1996年至2005年的CRSP和Compustat的股票数据,以及OptionMetrics的期权数据，且文中提及股票市场流动性较低,SKEW的可预测性更强,故选择USA TOP3000,Neut文中并未明确提及，尝试后选择Fast

最初直接尝试

`implied_volatility_call_10-implied_volatility_put_10`

考虑到该字段的覆盖率问题，对数据进行处理

已经可以看到明显信号但是turnover仍然过高，最后看到文章末尾的图表想到使用ts_kurtosis计算skew的峰度值

使用ts_kurtosis计算skew的峰度值

alpha表现有明显提升

增强Alpha的信号

文章还提到成交量加权的波动率偏度，故采用volume分组中性化

Sharpe和returns均有少量提升

可提交的版本

`skew  = (rank(winsorize(ts_backfill(implied_volatility_call_10,5)-ts_backfill(implied_volatility_put_10,5),std = 4))); a`
- [code_template] `rank(winsorize(ts_backfill(implied_volatility_call_10,5)-ts_backfill(implied_volatility_put_10,5),std = 4)))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
