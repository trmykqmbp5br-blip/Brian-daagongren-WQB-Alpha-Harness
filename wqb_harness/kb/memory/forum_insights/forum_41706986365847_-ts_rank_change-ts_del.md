---
title: "【操作符深度解析】ts_rank_change：比 ts_delta 更好的变化检测方式"
type: forum_insight
permalink: memory/forum_insights/forum_41706986365847_-ts_rank_change-ts_del
item_id: 41706986365847
votes: 0
tags: [forum, high_turnover]
---

# 【操作符深度解析】ts_rank_change：比 ts_delta 更好的变化检测方式

## Observations
- [summary] 做变化检测时，大部分人第一反应是
`ts_delta(x, d)`
。但
`ts_delta`
有一个隐性缺陷：它对信号的绝对值高度敏感。同一只股票，eps_forecast 从 1.0 变到 1.2（+20%）和从 100 变到 102（+2%），ts_delta 的返回值分别是 0.2 和 2——后者看起来"变化更大"，但实际上每股盈利的变动比例远小于前者。在横截面上比较时，这种绝对值偏差会导致大数值的股票天然排在前面。
`ts_rank_change(x, d)`
解决了这个问题。它不是算绝对差值，而是算过去 d 天里 x 的排名变化量。
一、三个使用场景
场景 1：消除量纲差异
在做跨行业的基本面比较时，科技股的 revenue 和零售股的 revenue 量级差了两个数量级。用
`ts_delta(revenue, 252)`
的话，大公司的变化绝对量永远排在前面，小公司几乎选不到。换成
`ts_rank_change(revenue, 252)`
后，比较的是"这家公司在截面中的排名是不是在上升"，量纲问题自然消失。
场景 2：配合行业分组做"行业内改善度"
`group_rank(ts_rank_change(earnings_yield, 90), industry)`
测量的是：每一只股票在其所属行业中，盈利能力排名的改善幅度。相比于"行业中性化后的估值绝对值"（传统做法），这个信号额外捕捉了一个信息——改的是排名改善的速度，而不只是排名的位置。
场景 3：替代 ts_delta 做低 turnover 变化信号
ts_rank_change 天然比 ts_delta 的 turnover 低。因为排名变化的离散度远小于绝对值变化——一只股票的 eps 可能从 5 变到 8（60% 的变化），但截面排名可能只从 73% 分位移到 76% 分位。rank_change 压缩了信号变动幅度，等于在表达式层面做了一层"内置平滑"，减少了外部加 decay 的需求。
二、和 ts_delta 的一个关键差异
ts_delta 处理的是原始数值的时间差，ts_rank_change 处理的是截面排名的时间差。如果原始值的波动主要来自"整体市场一起涨跌"（比如牛市中所有股票都在涨），ts_delta 会认为"每只股票都在变"，信号区分度下降。ts_rank_change 看的是相对排名，只要排序不变，信号就稳定——这在牛熊切换期特别有用，因为大多数股票同涨同跌的时候，排序的变化才真正有意义。
- [code_template] `ts_delta(x, d)`
- [code_template] `ts_rank_change(x, d)`
- [code_template] `ts_delta(revenue, 252)`
- [code_template] `ts_rank_change(revenue, 252)`
- [code_template] `group_rank(ts_rank_change(earnings_yield, 90), industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
