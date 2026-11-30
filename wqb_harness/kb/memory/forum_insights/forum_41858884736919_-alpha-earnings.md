---
title: "【Alpha灵感】Earnings数据集实战指南 — 从电话会议到财报事件驱动的Alpha信号"
type: forum_insight
permalink: memory/forum_insights/forum_41858884736919_-alpha-earnings
item_id: 41858884736919
votes: 0
tags: [forum, self_correlation]
---

# 【Alpha灵感】Earnings数据集实战指南 — 从电话会议到财报事件驱动的Alpha信号

## Observations
- [summary] ## 前言：Earnings数据集的独特定位

在BRAIN平台的16大数据集类别中，Earnings（财报事件）数据集是一个**小而精**的存在。它不像PV或Model数据集那样有海量字段，但它的独特之处在于——**它捕捉的是财报电话会议这一特定事件中的情感信号**。

Earnings虽然整体有效字段数量不算最多，但其信号具有天然的**低相关性**和**事件驱动特性**，是构建差异化Alpha组合的优质选择。

## 1. Earnings数据集全景

### 1.1 数据集概览

| 数据集 | 核心字段类型 | 覆盖度 | 金字塔倍率 | 竞争度 |

|--------|------------|--------|-----------|--------|

| earnings1 | 电话会议情感、管理层语调 | 中等 | 1.3 | 中等 |

### 1.2 核心数据字段

earnings1数据集主要包含以下几类字段：

| 字段类别 | 示例 | 说明 |

|---------|------|------|

| 电话会议情感 | `call_sentiment` | 会议整体的情感评分 |

| 管理层语调 | `management_tone` | 管理层发言的积极/消极程度 |

| 问答环节 | `qa_sentiment` | 分析师问答环节的情感变化 |

| 财务指标 | `eps_surprise` | 实际EPS vs 一致预期 |

| 前瞻指引 | `guidance_change` | 管理层对未来业绩指引的变化 |

## 2. 核心策略框架

### 2.1 策略1：电话会议情感信号（最直接）

电话会议的情感得分是earnings1数据集最直接有效的信号：

```python

# 基础版：电话会议情感得分

ts_rank(earnings1::call_sentiment, 252)

# 增强版：情感变化（环比）

ts_rank(ts_delta(earnings1::call_sentiment, 1), 252)

```

**经济逻辑**：管理层在电话会议中的语气和措辞，往往能反映他们对公司未来业绩的真实看法。积极的管理层语调预示着未来业绩向好，而回避问题或语气消沉则可能是负面信号。

### 2.2 策略2：EPS Surprise + 电话会议情感双重确认

将财报的实际表现（EPS Surprise）与管理层的态度（Call Sentiment）结合起来：

```python

# 双重确认信号

ts_rank(earnings1::eps_surprise, 252) *

ts_rank(earnings1::call_sentiment, 252)

```

**经济逻辑**：当EPS超预期且管理层语调积极时，这是最强的正面信号。反之，EPS超预期但管理层语气谨慎，可能意味着一次性收益或未来隐忧。

## 3. 实战参数设置

### 3.1 推荐配置

| 参数 | 推荐值 | 说明 |

|------|--------|------|

| Region | USA | Earnings数据在USA覆盖最全 |

| Universe | TOP3000 | 覆盖有财报电话会议的公司 |

| Delay | 1 | 财报发布后需1天处理 |

<
- [code_template] `ts_rank(earnings1::call_sentiment, 252)`
- [code_template] `ts_rank(ts_delta(earnings1::call_sentiment, 1), 252)`
- [code_template] `ts_rank(earnings1::eps_surprise, 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[SELF_CORRELATION]]
