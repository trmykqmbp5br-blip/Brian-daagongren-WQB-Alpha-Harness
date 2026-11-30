---
title: "CW (CONCENTRATED_WEIGHT) 知识融合：从黑盒 FAIL 到结构化诊断"
type: forum_insight
permalink: memory/forum_insights/forum_41673194693271_cw-concentrated_weight
item_id: 41673194693271
votes: 0
tags: [forum, concentrated_weight]
---

# CW (CONCENTRATED_WEIGHT) 知识融合：从黑盒 FAIL 到结构化诊断

## Observations
- [summary] 背景

CONCENTRATED_WEIGHT（CW）FAIL 是 BRAIN 平台上最令人困惑的检测失败之一。过去，当我们看到一个 alpha 因为 CW FAIL 被拒时，只能看到一行 "CONCENTRATED_WEIGHT — FAIL"，没有任何关于为什么失败、如何修复的指引。这导致大量的 trial-and-error：尝试 truncation、signed_power、ts_rank、tdl 等各种操作符，大多数时候是盲目的。

CW 知识文章分析

通过对论坛上两篇深度 CW 文章（CW-1 和 CW-2）的系统分析，我们提取了 7 种不同的 CW 根因类型，分布在 3 个层面上：

7 种根因类型

覆盖率不足
（数据层）— 数据集在目标 region/universe 覆盖率 < 40%

窗口长度临界
（结构层）— CW 阈值卡在特定窗口边界（乘法 22-24d / 减法 ~66d）

事件型字段稀疏
（数据层）— EARNINGS/consensus 等季度/不定期更新数据

vwap/cap 结构性 CW
（结构层）— vwap/cap × institutional 等特定组合

分类编码字段等值集中
（分布层）— fnd14 等整数编码字段比率结构

同数据集组合覆盖叠加
（数据层）— 多字段组合后 NaN 叠加

高覆盖率假安全
（分布层）— mdl26 覆盖率 > 90% 但仍 CW FAIL

12 种修复策略

每种根因都有对应的优先修复策略和明确的无效修复清单：

更换数据集（REPLACE_DATASET）

跨 Category rank 加法（CROSS_CATEGORY_RANK_ADD）

ts_backfill(60) / ts_backfill(150) 回填

ts_mean(5) 预平滑（CW-2 验证甜点窗口）

双层平滑 tdl_tmean_double

INDUSTRY 中性化（替代 FAST/MARKET）

窗口微调 ±2-5 天

跨数据集组合（禁止同数据集叠加）

group_count + NaN filter

知识融合架构

我们将 CW 知识系统性地集成到了 BRAIN 开发框架的 6 个入口点：

`cw_knowledge.py（诊断中枢）
├──→ mcp_tools/validate.py — check_submission_tests 返回 cw_diagnosis
├──→ mcp_tools/cw_analyze.py — 独立 CW 诊断 MCP 工具
├──→ core/perf_checker.py — Python alpha 源码 CW 风险扫描
├──→ pipeline/hook_engine.py — 批量回测实时 CW 自检
├──→ knowledge/unified_store.py — query_context 注入 CW 警告
└──→ knowledge/context_builder.py — Prompt 中自动包含 CW 风险警告`

诊断引擎工作流程

当遇到 CONCENTRATED_WEIGHT FAIL 时，系统自动执行决策树：

提取表达式中的字段名

按优先级检查：覆盖率不足 → 分类编码字段 → 事件型字段 → mdl26 → 同数据集组合 → vwap/cap → 窗口敏感度

返回结构化诊断结果：根因类型 + 置信度 + 推荐修复 + 无效修复

关键发现

truncation 对 type 5（分类编码）完全无效
— 同样的操作符试 50 个变体也是浪费时间
- [code_template] `ts_backfill(60) / ts_backfill(150)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
