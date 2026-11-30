---
title: "【Alpha Idea】analyst10数据集 - 分析师预期差异构建alpha信号"
type: forum_insight
permalink: memory/forum_insights/forum_43524498271895_-alpha-idea-analyst10
item_id: 43524498271895
votes: 0
tags: [forum, concentrated_weight]
---

# 【Alpha Idea】analyst10数据集 - 分析师预期差异构建alpha信号

## Observations
- [summary] 1. 核心 Idea

这个想法来自对 analyst10 数据集中字段命名结构的观察：很多字段本质上描述的是同一类分析师预期，只是改变了一个维度，例如 FY1/FY2、FQ1/FQ2、increase/decrease、sales/profit、v0/v2 等。

因此，一个自然的假设是：
两个同口径分析师字段相减，可以提取出“预期差异”或“预期斜率”，而这种差异可能对应市场尚未充分定价的信息

例如：FY2_pred_surps - FY1_pred_surps

代表分析师对远期盈利的乐观程度是否强于近期盈利。如果远期预期惊喜明显高于近期，可能说明公司有中长期盈利修复或成长预期；如果远期弱于近期，则可能说明短期利好不可持续。

这个逻辑可能带来超额收益的原因是：分析师预期调整通常不是一次性完成的，市场对不同期限、不同利润层级的预期差异也可能反应不充分。通过构造这种“预期结构差”，可以捕捉到单个字段里看不出来的相对信息。

2. 数据处理

使用 Dataset：analyst10: Performance-Weighted Analyst Estimates

关键字段类型主要包括：

pred_surps        预测惊喜，通常为 (smart estimates - consensus) / consensus
smart_ests        SmartEstimate 或加权分析师预测值
consensus         一致预期
normal_increase   正向修正数量或比例
normal_decrease   负向修正数量或比例
innovation_score  修正创新得分，很多字段本身已经是 increase - decrease
smun              分析师覆盖数量

典型字段例子：

anl10_prefy2_pred_surps_v2_1328
anl10_prefy1_pred_surps_v2_1348
anl10_analyst_innovation_pre_normal_increase_fy1
anl10_analyst_innovation_pre_normal_decrease_fy1
anl10_analyst_innovation_sal_innovation_score_fy2
anl10_analyst_innovation_sal_innovation_score_fy1

数据处理上，主要使用：ts_backfill(x, 120)

原因是分析师数据不是每天都有更新，直接使用原始字段会产生较多 NaN。ts_backfill 可以在 120 天窗口内使用最近有效值补齐，提高覆盖率。

进一步处理通常包括：

group_neutralize(x, sector)
group_rank(x, industry)
winsorize / truncation
rank / zscore

目的是减少行业暴露、极值影响和不同股票间量纲差异。

3. 实现方式

最基础的实现方式是：

`group_neutralize(ts_backfill(<FY2_pred_surps/>, 120) - ts_backfill(<FY1_pred_surps/>, 120),sector)`

含义是：比较同一股票远期和近期预测惊喜的差异，并去掉 sector 层面的共同影响。

可以归纳出几类具体实现。

期限结构差：

`ts_backfill(anl10_prefy2_pred_surps_v2_1328, 120)-ts_backfill(anl10_prefy1_pred_surps_v2_1348, 120)`

解释：远期 FY2 预期惊喜减去近期 FY1
- [code_template] `ts_backfill(x, 120)`
- [code_template] `group_neutralize(x, sector)`
- [code_template] `group_rank(x, industry)`
- [code_template] `group_neutralize(ts_backfill(<FY2_pred_surps/>, 120) - ts_backfill(<FY1_pred_surps/>, 120),sector)`
- [code_template] `ts_backfill(anl10_prefy2_pred_surps_v2_1328, 120)-ts_backfill(anl10_prefy1_pred_surps_v2_1348, 120)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
