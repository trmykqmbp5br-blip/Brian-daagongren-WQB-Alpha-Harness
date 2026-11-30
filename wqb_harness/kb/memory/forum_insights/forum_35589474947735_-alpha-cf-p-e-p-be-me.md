---
title: "【Alpha灵感】基于CF/P、E/P、 BE/ME实现的综合价值因子"
type: forum_insight
permalink: memory/forum_insights/forum_35589474947735_-alpha-cf-p-e-p-be-me
item_id: 35589474947735
votes: 0
tags: [forum, low_sharpe]
---

# 【Alpha灵感】基于CF/P、E/P、 BE/ME实现的综合价值因子

## Observations
- [summary] 引用报刊：The Cross‐Section of Expected Stock Returns

作者：Fama & French

概述：本文挑战了经典Sharpe-Lintner-Black资产定价模型，指出β无法解释1963-1990年间美股横截面收益差异。相反，市值（ME）与账面市值比（BE/ME）两个易获取的变量即可吸收规模、杠杆、E/P等因子的解释力，且效应稳健。小市值、高BE/ME股票收益显著更高，可能反映相对困境风险或市场错误定价。无论理性多因子还是非理性过度反应框架，结果均对β定价角色提出质疑，并为投资组合构建与绩效评估提供新基准。

Alpha Idea：初步设想，本文受 Fama & French (1992) 关于 BE/ME 在横截面解释力的启发，但为提升信号的时效性与可实盘性，并非直接复现论文的横截面 HML 组合。而是对每只个股采用基于其自身历史的时序标准化信号

设置：

使用数据：

bookvalue_p：Book Value Per Share

close：Daily close price

alpha表达式：

`ts_zscore(divide(bookvalue_ps, close), 252)`

使用每股账面价值除以股价计算BE/ME，并进行时序标准化

回测后我发现这个理论上应该有效的因子，实际表现极其不稳定

2018年亏、2021年亏、2022年几乎不赚钱，三年表现不佳，这肯定不是随机波动能解释的

原因可能是BE/ME依赖年报数据，这意味着alpha大部分时间都在使用“过时”的信息做决策，在快速变化的市场中，滞后的信号必然导致表现不佳

在 Fama & French (1992) 的横截面分析中，E/P、杠杆等变量在控制市值（ME）与账面市值比（BE/ME）后不再显著，显示 BE/ME 在静态横截面上“吸收”了这些变量所反映的估值信息。然而在实际高频应用中，BE/ME 依赖年报数据更新缓慢，而 E/P 与 CF/P 通常按季度或更高频更新，能更及时反映盈利和现金流变化。本文并非在统计意义上认为 E/P、CF/P 含有 BE/ME 未捕捉的长期结构性信息，而是从
信号时效性与实现可行性
角度，将其作为 BE/ME 的动态补充，用以提升因子的响应速度与稳定性。

E/P（市盈率的倒数）：季度财报更新，比年报频繁

CF/P（现金流收益率）：同样可以季度更新

这些都能更及时反映公司估值变化，我选用了以下数据字段来补充BE/ME：

eps：Earnings Per Share (Basic) - Including Extraordinary Items

cashflow_op：Operating Activities - Net Cash Flow

cap：Daily market capitalization (in millions)

最终的alpha表达式：

value_bm = divide(bookvalue_ps, close);

value_ey = divide(eps, close);

value_cfy = divide(cashflow_op, cap);

add(

ts_zscore(value_bm, 252),

&nb
- [code_template] `ts_zscore(divide(bookvalue_ps, close), 252)`
- [code_template] `ts_zscore(value_bm, 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
