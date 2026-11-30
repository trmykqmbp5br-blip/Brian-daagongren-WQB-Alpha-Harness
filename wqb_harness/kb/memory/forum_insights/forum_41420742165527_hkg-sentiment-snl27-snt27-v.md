---
title: "HKG sentiment (snl27/snt27) 三种 vec_sum 后处理路径实测对比"
type: forum_insight
permalink: memory/forum_insights/forum_41420742165527_hkg-sentiment-snl27-snt27-v
item_id: 41420742165527
votes: 0
tags: [forum, high_turnover, low_sharpe, self_correlation]
---

# HKG sentiment (snl27/snt27) 三种 vec_sum 后处理路径实测对比

## Observations
- [summary] # HKG sentiment (snl27/snt27) 三种 vec_sum 后处理路径实测对比

## 背景

平台 6 月 1 日公告上线了 **56,000+ 新字段**，包括多个 sentiment 新数据集（`news_sentiment_enriched`, `retail_sentiment_cn`, `forum_sentiment` 等）。结合我最近在 HKG 提交的三个 sentiment alpha，分享**同一数据类别下 `vec_sum` + 不同后处理路径的实测效果对比**，供大家在新数据集上参考。

## 三条路径对比

三个 alpha 均使用 HKG sentiment 数据（snl27/snt27），核心都用 `vec_sum` 聚合向量字段，但**后处理链路不同**，最终 Sharpe 和 PPAC 分化明显：

| 路径 | 核心表达式 | Sharpe | PPAC | neutralization | universe | decay |
|------|-----------|--------|------|----------------|----------|-------|
| **路径 1** | `group_backfill(rank(clamp(vec_sum(snl27_relpopularity08), -2.5, 2.5)), industry, 5)` | **1.64** | **0.65** | INDUSTRY | TOP800 | 5 |
| **路径 2** | `group_rank(ts_zscore(ts_backfill(vec_sum(snt27_totalcountrydomains_34), 5), 66), industry)` | **1.70** | **0.40** | MARKET | TOP500 | 8 |
| **路径 3** | `a=vec_sum(snt27_rank); winsorize(ts_vector_neut(ts_mean(a,22)-ts_mean(a,66), ts_mean(a,120), 66), std=3)` | **1.75** | **0.15** | SLOW_AND_FAST | TOP500 | 5 |

### 路径 1：简单稳健，高 PPAC (0.65)

**操作符链：** `vec_sum` → `clamp(-2.5, 2.5)` → `rank` → `group_backfill(industry, 5)`

**特点：**
- **截断极值** (`clamp`) 控制异常，适合 coverage 不稳定的向量字段
- **industry backfill** 用行业均值填充缺失，保留行业特征
- **高 PPAC (0.65)** 说明信号与现有 power pool 相关性高，属于**主流因子增强方向**

**适用场景：** 数据 coverage 一般、希望快速验证信号、可接受较高 PPAC

---

### 路径 2：主动填充，中 PPAC (0.40)

**操作符链：** `vec_sum` → `ts_backfill(5)` → `ts_zscore(66)` → `group_rank(industry)`

**特点：**
- **ts_backfill(5)** 主动填充最近 5 天缺失，比 `group_backfill` 更激进
- **ts_zscore(66)** 标准化 66 天滚动窗口，去除时间趋势
- **MARKET 中和 + decay 8**，turnover 更低 (0.124 vs 0.139)
- **PPAC 0.40** 介于高低之间，既有一定独立性又不过于极端

**适用场景：** sentiment 字段更新不连续、需要更主动的缺失处理、追求中等相关性

---
- [code_template] `group_backfill(rank(clamp(vec_sum(snl27_relpopularity08), -2.5, 2.5)), industry, 5)`
- [code_template] `group_rank(ts_zscore(ts_backfill(vec_sum(snt27_totalcountrydomains_34), 5), 66), industry)`
- [code_template] `vec_sum(snt27_rank)`
- [code_template] `winsorize(ts_vector_neut(ts_mean(a,22)-ts_mean(a,66), ts_mean(a,120), 66), std=3)`
- [code_template] `group_backfill(industry, 5)`
- [code_template] `ts_backfill(5)` → `ts_zscore(66)` → `group_rank(industry)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
