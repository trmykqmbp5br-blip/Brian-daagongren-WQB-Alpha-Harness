---
title: "【Alpha灵感】Cash Flow over Enterprise Value ratio and Investor Caution"
type: forum_insight
permalink: memory/forum_insights/forum_32314158669335_-alpha-cash-flow-over-enterpri
item_id: 32314158669335
votes: 0
tags: [forum, general]
---

# 【Alpha灵感】Cash Flow over Enterprise Value ratio and Investor Caution

## Observations
- [summary] 研究课题：Free Cash Flow, Enterprise Value, and Investor Caution

链接：
https://www.researchgate.net/publication/228319760_Free_Cash_Flow_Enterprise_Value_and_Investor_Caution

Abstract:
By analyzing actual cash flows in comparison with enterprise values (market capitalization plus debt minus cash) we document that the market dramatically undervalues firms. The findings suggest that the equity market has an extraordinarily high discount rate which negates future earnings in the calculus of firm value. That is, the discount rate is so high that the vast majority of future cash flows are virtually ignored.

我们从这个简单且知名的 alpha 表达式开始：

`ts_zscore(cashflow_op/enterprise_value,63)`

Alpha 想法：

我们将使用另一个变量替代 operating cashflow over enterprise value 的比率：

`mdl77_2400_vefcomtt`

定义（来自 WorldQuant Brain）：

TTM Operating Cash Flow-to-Enterprise Value
：被定义为股票的过去 12 个月运营现金流每股值除以每股企业价值。

Alpha 表达式：

`-ts_zscore(mdl77_2400_vefcomtt,63)`
- [code_template] `ts_zscore(cashflow_op/enterprise_value,63)`
- [code_template] `ts_zscore(mdl77_2400_vefcomtt,63)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
