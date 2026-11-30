---
title: "Model25 Earnings Quality 数据集 Alpha 因子研究报告"
type: forum_insight
permalink: memory/forum_insights/forum_41015010677399_model25-earnings-quality-alp
item_id: 41015010677399
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe]
---

# Model25 Earnings Quality 数据集 Alpha 因子研究报告

## Observations
- [summary] # Model25 Earnings Quality 数据集 Alpha 因子研究报告 ## 摘要 本研究对 WorldQuant BRAIN 平台 Model25（Earnings Quality）数据集进行系统性 Alpha 因子探索。数据集包含 430 个字段，覆盖 USA/D1/TOP3000，金字塔乘数 1.4。研究聚焦 alphaCount=0 的未点塔字段，通过 1 字段加3操作符模板生成并回测 8 个候选因子。 **关键词**: Earnings Quality, Alpha Factor, Exclusions Component, Pyramid Gap, USA/D1 --- ## 1. 研究背景 ### 1.1 数据集概述 Model25 数据集（Earnings Quality）基于盈余质量模型，包含以下核心子模块： - Accruals Component: 应计项目成分 - Cash Flow Component: 现金流成分 - Earnings Quality Score: 盈余质量综合评分 - Exclusions Component: 排除项成分 - Balance Sheet Variables: 资产负债表变量 - EPS Variables: 每股收益变量 ### 1.2 研究目标 - 识别 alphaCount=0 的未点塔字段 - 生成简洁有效的 Alpha 表达式 - 评估因子在 IS 期间的表现 - 筛选具备提交潜力的候选因子 --- ## 2. 研究方法 ### 2.1 字段筛选 从 430 个字段中筛选出 4 个 alphaCount=0 的未点塔字段： | 字段 ID | 描述 | Coverage | alphaCount | |---------|------|----------|------------| | accruals_component_raw_score | 应计项目成分原始百分位分数 | 88.94% | 0 | | cash_flow_component_raw_score | 现金流成分原始百分位分数 | 88.94% | 0 | | earnings_quality_raw_score | 盈余质量区域相对百分位排名 | 88.21% | 0 | | exclusions_component_percentile | 排除项因子百分位分数 | 91.85% | 0 | ### 2.2 表达式模板 采用 1 字段 + ≤3 操作符的简洁模板： - 模板A: rank(field) - 模板B: rank(group_neutralize(rank(field), industry)) - 模板C: rank(ts_rank(field, period)) ### 2.3 回测参数 | 参数 | 值 | |------|-----| | Region | USA | | Delay | D1 | | Universe | TOP3000 | | Neutralization | INDUSTRY | | Start Date | 2014-01-01 | | End Date | 2023-12-31 | | Pasteurization | ON | --- ## 3. 回测结果 ### 3.1 全部因子表现 | # | Alpha ID | 表达式 | Sharpe | Fitness | Turnover | 状态 | |---|----------|--------|--------|---------|----------|------| | 1 | wpeMWnpp | rank(exclusions_component_percentile) | 1.15 | 0.60 | 2.83% | WARNING | | 2 | mLXMQxEE | rank(earnings_quality_raw_score) | 0.54 | 0.35 | 1.92% | FAIL | | 3 | E5KXxg5r | rank(group_neutralize(rank(earnings_quality_raw_score), industry)) | 0.54 | 0.33 | 2.00% | FAIL | | 4 | RRrnP2Jd | rank(accruals_component_raw_score) | 0.32 | 0.15 | 2.36% | FAIL | | 5 | ZYoeN2Y0 | rank(group_neutralize(rank(accruals_component_raw_score), industry))
- [code_template] `rank(field) - 模板B: rank(group_neutralize(rank(field), industry)) - 模板C: rank(ts_rank(field, period))`
- [code_template] `rank(exclusions_component_percentile) | 1.15 | 0.60 | 2.83% | WARNING | | 2 | mLXMQxEE | rank(earnings_quality_raw_score)`
- [code_template] `rank(group_neutralize(rank(earnings_quality_raw_score), industry))`
- [code_template] `rank(accruals_component_raw_score) | 0.32 | 0.15 | 2.36% | FAIL | | 5 | ZYoeN2Y0 | rank(group_neutralize(rank(accruals_component_raw_score)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
