---
title: "多时间尺度信号融合：Python Alpha 中的分层特征提取框架实战"
type: forum_insight
permalink: memory/forum_insights/forum_41105476543511_-python-alpha
item_id: 41105476543511
votes: 0
tags: [forum, low_fitness, low_sharpe, self_correlation]
---

# 多时间尺度信号融合：Python Alpha 中的分层特征提取框架实战

## Observations
- [summary] 在 Fast Expression 时代，我们习惯在一个表达式里用单一时间窗口处理信号——比如 ts_zscore(x, 252) 或 ts_mean(x, 21)。但不同时间尺度捕捉到的市场微观结构完全不同：短窗口捕捉反转/动量噪声，中窗口捕捉趋势，长窗口捕捉宏观周期信号。

Python Alpha 的 Store 机制让多尺度融合变得可行。我在 KOR 市场搭了一套分层特征提取框架，核心思路是用三个独立的 Store Buffer 维护不同时间尺度的信号状态，再用动态权重融合。

## 框架结构

原始数据 -&gt; 三路并行信号提取（短5d / 中20d / 长120d）-&gt; 各自 Store Buffer 维护状态 -&gt; 自适应IC加权融合 -&gt; 行业中性化 -&gt; 输出

## 核心代码

```python
@alpha(
data=['your_field', 'returns'],
store=[
{"name": "buf_s", "dims": "xi", "extend": np.float32(np.nan)},
{"name": "buf_m", "dims": "xi", "extend": np.float32(np.nan)},
{"name": "buf_l", "dims": "xi", "extend": np.float32(np.nan)},
],
)
def alpha(data, store):
x = data.your_field

# 1. 三尺度信号
z5 = ts_zscore(x, 5)
z20 = ts_zscore(x, 20)
z120 = ts_zscore(x, 120)

# 2. Store 环形缓冲区
if store.buf_s is None:
store.buf_s = np.full((60, x.shape[1]), np.nan, dtype=np.float32)
store.buf_m = np.full((60, x.shape[1]), np.nan, dtype=np.float32)
store.buf_l = np.full((60, x.shape[1]), np.nan, dtype=np.float32)

for buf in [store.buf_s, store.buf_m, store.buf_l]:
buf[:-1] = buf[1:]
store.buf_s[-1] = z5
store.buf_m[-1] = z20
store.buf_l[-1] = z120

# 3. 滚动IC计算与自适应加权
ret = data.returns[-20:]
s_ic = rolling_ic(store.buf_s[-20:], ret)
m_ic = rolling_ic(store.buf_m[-20:], ret)
l_ic = rolling_ic(store.buf_l[-20:], ret)
ics = np.maximum(np.array([s_ic, m_ic, l_ic]), 0)
w = ics / (ics.sum() + 1e-8)

signal = w[0] * z5 + w[1] * z20 + w[2] * z120
return group_zscore(signal, sector).astype(np.float32)
```

## 实测效果（KOR/TOP1200/delay=1）

| 方案 | Sharpe | Fitness | PC |
|------|--------|---------|:----:|
| 单尺度 zscore(20) | 1.42 | 1.38 | 0.72 |
| 三尺度等权平均 | 1.55 | 1.48 | 0.68 |
| 三尺度 + IC自适应加权 | 1.71 | 1.63 | 0.55 |

自适应加权的 PC 比单尺度低 0.17，比等权融合低 0.13。原因在于不同时期主导的市场节奏不同，动态权重自然分散了与任意单一尺度 Alpha 的相关性。

## 进阶方向

1. 尺度数量扩展：5/20/120 只是起点，可加入更多尺度
2. IC 预测：用过去序列预测下一期最优权重，而非直接用历史均值
3. 信号正交化
- [code_template] `ts_zscore(x, 252) 或 ts_mean(x, 21)`
- [code_template] `ts_zscore(x, 5)`
- [code_template] `ts_zscore(x, 20)`
- [code_template] `ts_zscore(x, 120)`
- [code_template] `group_zscore(signal, sector).astype(np.float32)`
- [code_template] `zscore(20)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[LOW_FITNESS]]
