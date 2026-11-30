---
title: "用AI优化【Japan Robustness Sharpe】的一些工作流经验分享"
type: forum_insight
permalink: memory/forum_insights/forum_40531412200471_-ai-japan-robustness-sharpe
item_id: 40531412200471
votes: 0
tags: [forum, low_sharpe, concentrated_weight, low_margin]
---

# 用AI优化【Japan Robustness Sharpe】的一些工作流经验分享

## Observations
- [summary] ### 参数

- Region: ASI, Universe: MINVOL1M, Delay: 1, Decay: 1

- Neutralization: SUBINDUSTRY, Truncation: 0.08

### 核心逻辑

两个信号叠加：

1. **基本面质量信号**：在行业波动高时，做空基本面指标波动大的中小盘股（

-log(ts_std_dev(fnd28_value_18306q-fnd28_value_08316q,122))

2. **短期反转信号**：行业内对近期收益做反转（权重0.5）

### 唯一障碍

| 检查项 | 阈值 | 实际值 | 结果 |

|--------|------|--------|------|

| LOW_ASI_JPN_SHARPE | ≥ 1.0 | **0.88** | **FAIL** |

| 其他所有检查 | - | - | PASS |

## 二、优化探索过程（失败的尝试）

### 第1轮：调参数（6个变体）

- 降低反转权重到0.2 → JPN Sharpe 0.84（略差）

- 换Net Margin字段 → JPN Sharpe 0.73（更差）

- 去掉反转 → JPN Sharpe 0.80（更差）

- 放宽cap过滤到0.9 → JPN Sharpe 0.56（大幅恶化）

- 缩短fund std窗口到60 → JPN Sharpe 0.62（更差）

- 换ROA字段 → JPN Sharpe 0.60（更差）

**结论：微调参数无法解决根本问题。fnd28基本面的日本数据质量系统性偏弱。**

### 第2轮：改结构（6个变体 + 单独回测）

- 大盘股方向（cap<0.5）→ JPN Sharpe 0.24（方向完全反了）

- market分组替代sector → JPN Sharpe 0.66

- 经营现金流替代 → 总Sharpe为负值

- 去掉trade_when条件（连续信号）→ JPN Sharpe 0.46

- ROE替代 → JPN Sharpe 0.52

- 原始表达式+INDUSTRY中性化 → JPN Sharpe 0.81

- 原始表达式+decay=0 → JPN Sharpe 0.87

**结论：改变分组、中性化、衰减参数都没有实质性改善日本表现。核心问题在于表达式中基本面部分在日本不work。**

### 第3轮：标准化尝试（4个变体）

- group_rank标准化基本面信号 → JPN Sharpe 0.67

- 仅用营业利润率(08316q) → JPN Sharpe 0.68

- subindustry分组 → JPN Sharpe 0.68

- group_rank仅OPM → JPN Sharpe 0.48

**结论：排名标准化反而破坏了信号完整性，-log变换本身有价值。**

### 第4轮：decay=0 + 不同字段（4个变体）

- 毛利率(08306q)替代 → JPN Sharpe 0.65

- 原始+decay=0+反转0.3 → JPN Sharpe 0.84

- 波动阈值降至0.5 → JPN Sharpe 0.78

- 去掉条件简化表达式 → JPN Sha
- [code_template] `ts_std_dev(fnd28_value_18306q-fnd28_value_08316q,122))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_SHARPE]]
