---
title: "【Python Alpha】KOR 多塔融合实战：Fundamental+PV 双字段 rank-diff 模式突破"
type: forum_insight
permalink: memory/forum_insights/forum_41655014982935_-python-alpha-kor-fundame
item_id: 41655014982935
votes: 0
tags: [forum, high_turnover, low_sharpe]
---

# 【Python Alpha】KOR 多塔融合实战：Fundamental+PV 双字段 rank-diff 模式突破

## Observations
- [summary] 1. 背景

在 KOR 区域开发过程中，我最初集中在 Fundamental 塔（fnd17_yield，Sharpe 1.11）和 PV 塔（turnover，Sharpe 1.32）各自独立探索。但单字段的天花板很快达到 —— yield 的反转信号周期偏长（回填 63d 后 diff 44d），换手率虽低但 Sharpe 拉不上去；turnover 虽然 Sharpe 还算不错，但金字塔倍率只在 1.5x。

受到 JX84394 论坛帖「两条腿各自 rank 再相减」模式的启发，我尝试了
双字段横截面排名相减
的 Python Alpha 实现。结果出乎意料：
Sharpe 从单字段的 1.32 直接跃升至 1.85
，同时成功点亮 Fundamental(1.6x) 和 Price Volume(1.5x) 双塔。

2. 核心思路

关键发现：fnd17_yield（分红率）和 volume/cap（换手率）虽然量纲完全不同，但经过各自的横截面 rank 归一化到同一尺度后相减，产生了一个非常稳健的合成信号。

经济逻辑：高分红的公司通常处于成熟期，交易不活跃；但「高分红+异常活跃交易」的矛盾组合往往意味着市场正在重新定价该公司的价值 —— 这是一个经典的 mispricing 信号。

leg1
：ts_backfill(fnd17_yield, 63) 的横截面排名（正相关：越高越好）

leg2
：volume / (cap / close) 的横截面排名（负相关：异常换手是噪音）

合成信号
：rank(leg1) - rank(leg2)

再做一次 20d EMA 平滑，消除日间噪音

3. Python 代码

`from brain.alphas import alpha
import numpy as np
import numpy.typing as npt

@alpha(data=["fnd17_yield", "volume", "cap", "close"], store=[{"name":"ema","dims":"i","extend":np.float64(0)}])
def kor_dual_rank(data, store) -> npt.NDArray[np.float32]:
# leg1: yield rank (higher yield = better)
yield_vals = data.fnd17_yield[-1].astype(np.float32, copy=True)
yield_vals[yield_vals < -1e9] = np.nan

valid1 = np.isfinite(yield_vals)
rank1 = np.full(yield_vals.shape, np.nan, dtype=np.float32)
if valid1.sum() > 1:
order1 = np.argsort(np.argsort(yield_vals[valid1]))
rank1[valid1] = order1.astype(np.float32) / (valid1.sum() - 1)

# leg2: turnover rank (lower turnover = better, so negate)
cap_arr = data.cap[-1].astype(np.float32, copy=True)
cap_arr[cap_arr < -1e9] = np.nan
close_arr = data.close[-1].astype(np.float32, copy=True)
vol_arr = data.volume[-1].astype(np.float32, copy=True)
turnover = vol_arr / (cap_arr / (close_arr + 1e-8))

valid2 = np.`
- [code_template] `ts_backfill(fnd17_yield, 63)`
- [code_template] `rank(leg1) - rank(leg2)`
- [code_template] `rank (higher yield = better)`
- [code_template] `rank (lower turnover = better, so negate)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[HIGH_TURNOVER]]
