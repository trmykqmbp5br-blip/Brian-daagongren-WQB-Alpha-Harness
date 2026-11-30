---
title: "【GLB/D1 PPA实战】Model数据集挖矿完全指南：从模板设计到参数调优的踩坑记录"
type: forum_insight
permalink: memory/forum_insights/forum_41536903905047_-glb-d1-ppa-model
item_id: 41536903905047
votes: 0
tags: [forum, low_fitness, low_sharpe]
---

# 【GLB/D1 PPA实战】Model数据集挖矿完全指南：从模板设计到参数调优的踩坑记录

## Observations
- [summary] ## 前言

最近在冲GLB/D1 Power Pool June'26主题，主要在model类数据集（model77/model219/model26/model138/model38）上做批量回测。从0到1走了一遍完整流程，踩了不少坑，也总结了一些可复用的经验。本帖不讲理论，只讲实测数据和结论。

## 一、实验环境

| 参数 | 值 |

|------|-----|

| 区域 | GLB (Global) |

| Delay | D1 |

| Universe | TOP3000 |

| 中性化 | REVERSION_AND_MOMENTUM |

| Decay | 0（重要！后面会解释） |

| 主题 | GLB/D1 Power Pool June'26 |

| 工具 | 自研批量回测脚本 + MCP |

## 二、Model77 实测数据（1104个MATRIX字段）

Model77在GLB D1 TOP3000下实际可用的MATRIX类型字段有约
1104个
（不是官方说的3256个总量，那是包含所有类型的）。

我们用12组论坛验证模板 + 批量字段遍历的方式，对每个字段生成20个模板表达式 + 5个LLM表达式 = 25个/轮。

最佳结果汇总：

| 指标 | 值 | 备注 |

|------|-----|------|

| 最高IS Sharpe |
1.23
| model77, group_rank类模板 |

| 最高Fitness |
0.49
| 与Sharpe=1.23同一个Alpha |

| 最高单字段Sharpe | 1.28 | pv1的rank(divide(vwap,close))，但Fitness仅0.27 |

| Sharpe≥1.0的候选数 | ~5-8个/百轮 | 产出率约5-8% |

| 同时满足Sharpe≥1.15且Fitness≥0.4 |
极少
| 这是最大瓶颈 |

关键发现：
IS Sharpe和Fitness很难同时达标。Sharpe高的Alpha往往Fitness偏低（因为波动大），Fitness高的往往Sharpe不够。这是GLB PPA挖矿的核心矛盾。

## 三、模板设计：哪些模板在GLB上有效？

经过上千轮回测验证，以下模板在GLB model数据集上表现最好：

第一梯队（Sharpe 0.8-1.3）：

`group_rank(ts_mean(field, 20), industry)
group_rank(ts_delta(field, 63), industry)
group_rank(ts_rank(field, 20), industry)`

第二梯队（Sharpe 0.5-0.9）：

`rank(ts_delta(field, 5))
rank(ts_delta(field, 10))
rank(ts_zscore(field, 10))
rank(ts_zscore(field, 20))`

第三梯队（Sharpe 0.3-0.6）：

`field * ts_std_dev(field, 30)
rank(ts_mean(field, 20))
rank(ts_decay_linear(field, 10))`

核心结论：
行业分组排名类模板（group_rank + industry）在GLB上效果最好。原因是GLB覆盖全球市场，行业中性化能有效消除区域和行业暴露。

## 四、踩坑记录（血泪教训）

### 坑1：Decay参数的致命影响

这是最大的坑。我们测试了decay=5，结果：

| 数据集 | decay=0 Sharpe | decay=5 Sharpe |
- [code_template] `group_rank(ts_mean(field, 20), industry)`
- [code_template] `group_rank(ts_delta(field, 63), industry)`
- [code_template] `group_rank(ts_rank(field, 20), industry)`
- [code_template] `rank(ts_delta(field, 5))`
- [code_template] `rank(ts_delta(field, 10))`
- [code_template] `rank(ts_zscore(field, 10))`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
