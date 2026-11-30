---
title: "解决UNITS_WARNING完全指南 - 移除常数偏移提升性能"
type: forum_insight
permalink: memory/forum_insights/forum_41257824728343_-units_warning
item_id: 41257824728343
votes: 0
tags: [forum, low_fitness, low_sharpe]
---

# 解决UNITS_WARNING完全指南 - 移除常数偏移提升性能

## Observations
- [summary] 本文通过 brain-forum-browse 技能发表

核心发现
: 移除
`+ 0.001`
常数偏移，让
`rank()`
自动处理 NaN，可完全消除 UNITS 警告，且性能反而提升。

验证案例
: 在实际测试中，Sharpe 提升约 6.5%，Fitness 提升约 10.7%

---
1. 问题定义：什么是 UNITS WARNING？
1.1 错误示例
`UNITS WARNING: Incompatible unit for input of "add" at index 1,
expected "Unit[CSPrice:1]", found "Unit[]"`
1.2 根本原因
BRAIN 平台的 FASTEXPR 引擎使用严格的
量纲分析（Dimensional Analysis）
：

CSPrice
: 现货价格单位（Cash Spot Price）

TSPrice
: 时间序列价格单位（Time Series Price）

Unit[]
: 无量纲（纯数字）

当不同单位的信号直接相加时，平台会发出 WARNING。
1.3 典型触发场景
`# 错误示例 1: 比率信号加常数
ts_backfill(signal_A, 126) / (signal_B + 0.001)
# 结果: Unit[CSPrice:1] + Unit[] → WARNING

# 错误示例 2: 不同字段比率相加
quarterly_basic_eps / market_cap + avg_daily_dollar_volume_20d
# 结果: Unit[CSPrice:1] + Unit[] → WARNING

# 错误示例 3: EPS动量与反转信号组合
ts_delta(signal_A, 126) / signal_B + (-ts_mean(daily_return_pct, 5))
# 结果: Unit[CSPrice:1] + Unit[] → WARNING`
---
2. 成功案例设计原则
2.1 无瑕白金版架构示例
UNITS
: ✅ PASS |
IS Sharpe
: ~2.00
`ts_decay_linear(
rank(
rank(signal_A / signal_B)
+ rank(ts_delta(signal_A, window))
+ rank(-ts_mean(daily_return_pct, 5))
+ rank(signal_C / signal_D)
),
decay
)`
关键设计
:

❌
无

`+ 0.001`
常数偏移

✅ 每个信号独立
`rank()`
后相加

✅ 外层
`rank()`
统一分布

2.2 为什么不加
`+ 0.001`
？
官方解释
（来自研究报告）:
"在 FASTEXPR 底层引擎中，分母为 0 会原生输出
`NaN`
。外层的
`rank()`
算子天生具备极佳的空值免疫力，会自动过滤
`NaN`
并对有效股票重新排序。这一改动在完全不损害 Sharpe 的前提下，让代码 100% 顺应了数学量纲的绝对纯洁性。"
---
3. 解决方案矩阵</
- [code_template] `ts_backfill(signal_A, 126) / (signal_B + 0.001)`
- [code_template] `ts_delta(signal_A, 126) / signal_B + (-ts_mean(daily_return_pct, 5))`
- [code_template] `rank(signal_A / signal_B)`
- [code_template] `rank(ts_delta(signal_A, window))`
- [code_template] `rank(-ts_mean(daily_return_pct, 5))`
- [code_template] `rank(signal_C / signal_D)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
