---
title: "【技术专题】突破Self Correlation 0.8509限制的实战经验"
type: forum_insight
permalink: memory/forum_insights/forum_45293181382423_-self-correlation-0-8509
item_id: 45293181382423
votes: 0
tags: [forum, low_sharpe]
---

# 【技术专题】突破Self Correlation 0.8509限制的实战经验

## Observations
- [summary] Self Correlation是很多同学卡壳的点，今天分享我的突破方法：
**问题分析：**
当Self Correlation > 0.5时无法提交，即使是1.58的高Sharpe也会被拒绝。
**突破方案：**
✅ 双字段相加混合（最有效！）
```
group_rank(ts_mean(vec_max(f1) + vec_max(f2), N), subindustry)
```
经验值显示：ops=5，PC可从0.8+降至<0.7
✅ 参数轴微调技巧
- 沿参数n=26/28/30/34尝试
- 实测可实现PC单调下降：0.7117→0.7077→0.7046→0.6992
✅ 中性化选择策略
- **避免SLOW**：会把PC推到0.745-0.756
- **避免exchange分组**：PC 7.3左右
- **首选STATISTICAL**
**实测数据：**
| 结构 | PC值 | 结果 |
|------|------|------|
| industry+STATISTICAL | 0.89-0.93 | ✗ |
| subindustry双字段混合 | <0.70 | ✓ |
大家还有哪些降SC的技巧？🤔
麻烦路过帮我点个赞呀，一起提升社区分，努力建设六维中……
#SelfCorrelation #PC值 #量化研究
- [code_template] `group_rank(ts_mean(vec_max(f1) + vec_max(f2), N), subindustry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
