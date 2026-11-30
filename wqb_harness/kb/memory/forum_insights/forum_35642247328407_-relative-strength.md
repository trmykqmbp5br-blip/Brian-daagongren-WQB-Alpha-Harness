---
title: "基于 Relative Strength 策略的优化方案"
type: forum_insight
permalink: memory/forum_insights/forum_35642247328407_-relative-strength
item_id: 35642247328407
votes: 0
tags: [forum, high_turnover]
---

# 基于 Relative Strength 策略的优化方案

## Observations
- [summary] 作者：张雅琛

参考原论文:
https://support.worldquantbrain.com/hc/en-us/community/posts/5602317429655-Research-Paper-07-Relative-Strength-Strategies-for-Investing

原策略以 “板块相对强度” 为核心，融合反转信号实现了基础有效性，但存在
权重分配不精准（Top X 做多需求未满足）、部分年份收益波动大、高换手率侵蚀收益
等问题。以下从「核心痛点解决」「信号增强」「风险控制」「参数优化」四大维度展开优化，同时回应原策略的两大疑问。

一、核心痛点：精准实现 “只做多 Top X 板块”

原策略尝试用power函数加权，但仅弱化非 Top 板块权重，未彻底排除非目标板块，导致信号分散。优化思路是 “分位数筛选 + 精准权重分配”，通过条件判断锁定 Top N 板块，非 Top 板块直接置为无效值（NaN），实现纯多头聚焦。

1. 具体实现逻辑（以 “只做多前 20% 板块” 为例）

步骤 1：计算板块相对强度排名

保留原策略的 “成交量加权板块回报” 计算方式，确保与相对强度逻辑一致：

#  1. 计算成交量加权的板块月度回报（22天≈1个月，匹配原策略周期）

sector_return = group_mean(returns, volume, sector);

#  2. 计算过去22天板块回报总和（衡量相对强度）

sector_strength = ts_sum(sector_return, 22);

#  3. 对强度降序排名（1表示最强，0表示最弱）

sector_rank = rank(-sector_strength);

步骤 2：锁定 Top X 板块（设置筛选阈值）

根据目标 Top 比例设定阈值（如 Top20% 对应阈值 0.2），仅保留排名≤阈值的板块，其余置为 NaN：

#  定义Top阈值：只做多前20%板块（可调整为0.1=Top10%、0.3=Top30%）

top_threshold = 0.2;

#  筛选Top板块：非Top板块设为NaN（不参与投资）

top_s
- [code_template] `group_mean(returns, volume, sector)`
- [code_template] `ts_sum(sector_return, 22)`
- [code_template] `rank(-sector_strength)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
