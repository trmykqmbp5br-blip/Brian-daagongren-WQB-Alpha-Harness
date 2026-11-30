---
title: "KOR Python Alpha 实战：exp-MA 平滑降 Prod Correlation 的经验分享"
type: forum_insight
permalink: memory/forum_insights/forum_41105351479063_kor-python-alpha-exp-ma-p
item_id: 41105351479063
votes: 0
tags: [forum, low_fitness, low_sharpe, concentrated_weight, self_correlation]
---

# KOR Python Alpha 实战：exp-MA 平滑降 Prod Correlation 的经验分享

## Observations
- [summary] 最近在 KOR 市场用 Python Alpha 时发现一个降 prod correlation 的有效手段：用指数移动平均（exp-MA）做信号平滑，替代传统简单窗口截断。

## 核心发现

ts_mean + rank 这类组合的 PC 通常在 0.7-0.8，容易被判为 high correlation。而在 ts_mean 之前加一层 ts_decay_exp_window 做指数平滑后，PC 可降至 0.5-0.6，同时 Sharpe 基本不变。

**机理分析**：传统 ts_mean 对窗口内所有数据点等权处理，生成信号的"时间指纹"与大量已有 Alpha 高度相似。指数衰减加权改变了信号的时间结构——近期数据权重大、远期数据平滑衰减——使得信号在时序维度上的形态区别于大多数主流 Alpha，从而天然降低了 prod correlation。

## 实测数据（KOR/TOP1200/delay=1）

| 方案 | Sharpe | Fitness | PC |
|------|--------|---------|:----:|
| 原始表达（无平滑） | 1.63 | 1.58 | 0.78 |
| + exp-MA15 (factor=0.3) | 1.58 | 1.52 | 0.52 |
| + exp-MA5 (factor=0.5) | 1.60 | 1.55 | 0.61 |

PC 从 0.78 降至 0.52，Fitness 仅微降 0.06，性价比很高。

## 实现要点

在 Python Alpha 中用 Store 做 EWMA 持久化即可，核心代码：

```python
@alpha(
data=['your_field'],
store=[{"name": "smooth", "dims": "i", "extend": np.float32(np.nan)}],
)
def alpha(data, store):
raw = ts_zscore(data.your_field, 252) # 或者其他信号
# exp-MA 平滑
if store.smooth is None:
store.smooth = np.full(raw.shape[0], np.nan, dtype=np.float32)
decay = 0.3 # factor越小越平滑
store.smooth = decay * raw + (1 - decay) * store.smooth
signal = group_zscore(store.smooth, sector)
return signal.astype(np.float32)
```

如果是 FastExpr，直接用 ts_decay_exp_window(x, d, factor=f) 替代 ts_mean(x, d) 即可，语法更简洁。

## 适用场景

- PC &gt; 0.7 需要降相关性的 Alpha
- 使用 ts_mean / ts_sum 等均权历史算子的表达式
- 信号本身有较强自相关性（非白噪声）的场景，平滑效果更明显

## 注意事项

1. factor 参数控制衰减速度：factor 越小平滑越强、PC 降得越多，但 Fitness 也会下降更多，建议从 factor=0.3 开始调
2. 对已经使用 ts_decay_exp_window 的表达式效果有限
3. 配合 truncation=0.05 可以进一步降 PC，但注意 Fitness 衰减

欢迎大家在各自市场尝试，反馈效果！
- [code_template] `ts_zscore(data.your_field, 252)`
- [code_template] `group_zscore(store.smooth, sector)`
- [code_template] `ts_decay_exp_window(x, d, factor=f) 替代 ts_mean(x, d)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
