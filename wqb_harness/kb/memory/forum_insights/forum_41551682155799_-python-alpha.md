---
title: "【Python Alpha 挑战赛】高换手率因子优化经验分享"
type: forum_insight
permalink: memory/forum_insights/forum_41551682155799_-python-alpha
item_id: 41551682155799
votes: 0
tags: [forum, high_turnover, low_fitness, low_sharpe, concentrated_weight]
---

# 【Python Alpha 挑战赛】高换手率因子优化经验分享

## Observations
- [summary] ## 一、问题背景

在EUR区域使用 insiders类型 字段开发Alpha时，遇到一个经典问题：

```
rank(insiders_count)
S=2.75  F=1.42  TO=1.62  ▶ HIGH_TURNOVER FAIL!
```

换手率高达 **162%**，远超平台0.7的红线。常规手段（加大decay、调truncation）均无效——decay从0加到60，TO仅从1.62降到1.61，基本没变化。

经过 **100+轮实测、多种技术方案的对比**，本文整理了完整的高换手因子优化经验。

---

## 二、为什么换手率这么高？

### 2.1 字段特性

`insiders_count` 是一个**交易计数型字段**，每天的变化非常大。直接 `rank()` 后，信号的逐日变化幅度极大，导致仓位天天大幅调仓。

### 2.2 FastExpr的"金鱼记忆"

```python
# FastExpr 模式：今天只看今天的数据
w_t = f(x_t)               # 只看输入，不记得昨天仓位 → 每天仓位大动

# Python Alpha 模式：可以用 store 看昨天的仓位
w_t = g(x_t, w_{t-1})     # 可以看历史输出 → 有"维持原仓"选项
```

---

## 三、优化路线图

整个优化过程分为4个阶段，每个阶段解决不同的问题：

```
Phase 1: Python直转 → TO毫无变化 ❌
Phase 2: ts_mean先平滑再rank → TO降72% ✅
Phase 3: 中性化遍历 → CW/2Y/Fitness三大矛盾 ✅
Phase 4: signed_power + clip → 全部通过 ✅
```

---

## 四、Phase 1: Python直转（失败）

```python
# FastExpr
rank(insiders_count)

# Python 直转
def _rk(x):
# ... 自定义rank实现
sig = _rk(raw[-1])
```

**结果：**

| 指标 | FastExpr | Python直转 |
|:-----|:--------:|:----------:|
| Sharpe | 2.75 | 2.55 |
| Turnover | 1.62 ❌ | 1.53 ❌ |

**教训：** 单纯的语言转换不解决任何问题，换手率仍在150%以上。

---

## 五、Phase 2: ts_mean先平滑再rank（核心突破）

### 5.1 核心发现

```python
# ❌ 错误方式：直接rank原始数据
sig = _rk(raw[-1])           # TO = 1.53 ❌

# ✅ 正确方式：先均值平滑再rank
smooth = np.nanmean(raw[-5:], axis=0)
sig = _rk(smooth)             # TO = 0.45 ✅
```

**为什么有效？** `ts_mean` 在Python层面做了FIR低通滤波，去除了原始字段中的高频噪声。而 `settings.decay` 是在信号输出后做指数平滑，效果远不如在数据层面直接滤波。

### 5.2 均值窗口N的对比

| N | Sharpe | Fitness | TO | 2Y-Sharpe | 特点 |
|:-:|:------:|:-------:|:--:|:---------:|:----|
| **4** | **2.25** | 0.80 | 0.52 | **1.84** | 最高Sharpe和2Y |
| 5 | **2
- [code_template] `rank(insiders_count)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
