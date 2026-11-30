---
title: "[python Alpha 挑战赛] Store 使用体验：ts_mean(ts_zscore(...)) 计算的优化与分析"
type: forum_insight
permalink: memory/forum_insights/forum_41036889226263_-python-alpha-store-ts
item_id: 41036889226263
votes: 0
tags: [forum, general]
---

# [python Alpha 挑战赛] Store 使用体验：ts_mean(ts_zscore(...)) 计算的优化与分析

## Observations
- [summary] ### 背景

这两天我们尝试将一个 Fast Expression 表达式 `ts_mean(ts_zscore(imb5_score, 252), 21)` 转换为 Python Alpha，遇到了超时问题，基于论坛中前期关于store算子的宝贵分享，调试了几天终于跑通了，把经验分享出来，希望对大家上手复杂的python alpha有所帮助。

### 一、什么时候需要 store？

看这个表达式：`ts_mean(ts_zscore(field, 252), 21)`

FE 中一行搞定，但到 Python 里就要想：`ts_zscore` 算出每只股票的一个 z-score（1D），但外层的 `ts_mean` 需要 **21 天的 z-score 历史**（2D）才能算均值。

这就是 store 的典型场景——**嵌套 TS 算子，内层输出 1D，外层需要 2D 历史窗口**。

更一般地：只要你的 Python Alpha 需要在**不同交易日之间保持状态**（EWMA、滚动窗口、缓存等），就要用 store。

### 二、两种实现对比

#### 方案 A：无 store，lookback=273

```python
@alpha(data=['imb5_score'], store=[])
def auto_alpha(data, store):
T = data.imb5_score.shape[0]
z_list = []
for j in range(21):
i = T - 21 + j
sub = data.imb5_score[i - 251 : i + 1]
m = np.nanmean(sub, axis=0)
s = np.nanstd(sub, axis=0, ddof=0)
ok = (s > 0) & ~np.isnan(m)
z = np.full_like(data.imb5_score[i], np.nan)
z[ok] = (data.imb5_score[i, ok] - m[ok]) / s[ok]
z_list.append(z)
signal = np.nanmean(z_list, axis=0)
return signal.astype(np.float32)
```

**问题**：
- 每天算 21 次 z-score，计算量大
- lookback=273（252+21），数据量更大
- 实际提交时轮询超时（600s 不够），导致失败

#### 方案 B：store 环形缓冲区，lookback=252

```python
@alpha(
data=['imb5_score'],
store=[{"name": "z_buf", "dims": "xi", "extend": np.float32(np.nan)}],
)
def auto_alpha(data, store):
# ts_zscore(imb5_score, 252) — 每天只算 1 次
m = np.nanmean(data.imb5_score, axis=0)
s = np.nanstd(data.imb5_score, axis=0, ddof=0)
ok = (s > 0) & ~np.isnan(m)
z = np.full_like(data.imb5
- [code_template] `ts_mean(ts_zscore(...))`
- [code_template] `ts_mean(ts_zscore(imb5_score, 252), 21)`
- [code_template] `ts_mean(ts_zscore(field, 252), 21)`
- [code_template] `ts_zscore(imb5_score, 252)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[GENERAL]]
